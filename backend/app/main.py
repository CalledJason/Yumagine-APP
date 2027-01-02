import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from psycopg.types.json import Jsonb

from .auth import get_optional_user_id
from .db import close_pool, get_conn
from .gemini_service import generate_recipe
from .pricing_service import (
    build_catalog_prompt_lines,
    enrich_and_check_recipe,
    list_commodities_with_prices,
    load_catalog,
    resolve_owned_ids,
)
from .routers.auth import router as auth_router
from .routers.user import router as user_router
from .schemas import (
    AiReportRequest,
    AiReportResponse,
    CommodityItemResponse,
    CommodityPricePoint,
    RecipeRequest,
    RecommendedRecipeResponse,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    close_pool()


app = FastAPI(title="Yumagine API", version="0.3.0", lifespan=lifespan)

raw_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if raw_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=raw_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(auth_router)
app.include_router(user_router)


@app.get("/")
def root():
    return {
        "service": "Yumagine API",
        "version": "0.3.0",
        "status": "ok",
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    # Sengaja tanpa query DB agar tidak membangunkan compute Neon dari scale-to-zero
    return {"status": "ok"}


@app.get("/api/v1/commodities", response_model=list[CommodityItemResponse])
def get_commodities(region_slug: str = Query(default="jatim_provinsi", min_length=1)):
    try:
        return list_commodities_with_prices(region_slug=region_slug)
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal memuat katalog komoditas dari database: {e}",
        )


@app.get(
    "/api/v1/commodities/{commodity_id}/history",
    response_model=list[CommodityPricePoint],
)
def get_commodity_history(
    commodity_id: str,
    region_slug: str = Query(default="jatim_provinsi", min_length=1),
    days: int = Query(default=30, ge=7, le=365),
):
    try:
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT price_date::text, price_idr, source
                FROM public.daily_prices
                WHERE commodity_id = %s AND region_slug = %s
                ORDER BY price_date DESC
                LIMIT %s
                """,
                (commodity_id.strip().lower(), region_slug, days),
            ).fetchall()
        # Urut kronologis (lama -> baru) agar siap langsung dipakai grafik
        return list(reversed(rows))
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal memuat riwayat harga: {e}",
        )


@app.post("/api/v1/recipes/recommend", response_model=RecommendedRecipeResponse)
def recommend_recipe(req: RecipeRequest):
    try:
        commodities, _, allowed_units_map, _, _ = load_catalog(req.region_slug)
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal memuat data harga dari database: {e}",
        )

    catalog_guide = build_catalog_prompt_lines(commodities, allowed_units_map)
    owned_ids = resolve_owned_ids(req.bahan_tersedia, commodities)

    correction_note: str | None = None
    last_result: dict | None = None

    for attempt in range(2):
        try:
            raw_recipe = generate_recipe(
                req=req,
                catalog_guide=catalog_guide,
                correction_note=correction_note,
            )
        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=f"Gagal memanggil Gemini API: {e}",
            )

        enriched = enrich_and_check_recipe(
            recipe=raw_recipe,
            user_allergens=req.alergen,
            owned_commodity_ids=owned_ids,
            budget_rupiah=req.budget_rupiah,
            jumlah_porsi=req.jumlah_porsi,
            region_slug=req.region_slug,
        )
        last_result = enriched

        if not enriched["alergen_melanggar_db"]:
            return enriched

        if attempt == 0:
            violated = ", ".join(enriched["alergen_melanggar_db"])
            correction_note = (
                f"Percobaan sebelumnya masih memuat bahan bertag alergen terlarang ({violated}). "
                f"Ganti bahan tersebut dengan alternatif aman di daftar komoditas."
            )

    violated = ", ".join(last_result["alergen_melanggar_db"]) if last_result else ""
    raise HTTPException(
        status_code=422,
        detail=f"Resep ditolak filter alergen database setelah percobaan ulang: {violated}",
    )


@app.post("/api/v1/reports", response_model=AiReportResponse, status_code=201)
def create_ai_report(
    payload: AiReportRequest,
    user_id: str | None = Depends(get_optional_user_id),
):
    snapshot = (
        Jsonb(payload.recipe_snapshot) if payload.recipe_snapshot is not None else None
    )
    try:
        with get_conn() as conn:
            row = conn.execute(
                """
                INSERT INTO public.ai_reports (
                    user_id, recipe_title, reason, notes, recipe_snapshot
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id::text
                """,
                (
                    user_id,
                    payload.recipe_title,
                    payload.reason,
                    payload.notes,
                    snapshot,
                ),
            ).fetchone()
            conn.commit()
        return {"id": row["id"], "status": "received"}
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal menyimpan laporan AI: {e}",
        )