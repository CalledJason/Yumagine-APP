import os

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .db import get_supabase
from .gemini_service import generate_recipe
from .pricing_service import (
    build_catalog_prompt_lines,
    enrich_and_check_recipe,
    list_commodities_with_prices,
    load_catalog,
    resolve_owned_ids,
)
from .schemas import (
    AiReportRequest,
    AiReportResponse,
    CommodityItemResponse,
    RecipeRequest,
    RecommendedRecipeResponse,
)

app = FastAPI(title="Yumagine API", version="0.2.0")

# Izinkan CORS lokal (Chrome/web dev) atau daftar domain dari env CORS_ORIGINS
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


def _extract_user_id(authorization: str | None) -> str | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        res = get_supabase().auth.get_user(token)
        return str(res.user.id) if res and res.user else None
    except Exception:
        return None


@app.get("/")
def root():
    return {
        "service": "Yumagine API",
        "version": "0.2.0",
        "status": "ok",
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/commodities", response_model=list[CommodityItemResponse])
def get_commodities(region_slug: str = Query(default="jatim_provinsi", min_length=1)):
    try:
        return list_commodities_with_prices(region_slug=region_slug)
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal memuat katalog komoditas dari Supabase: {e}",
        )


@app.post("/api/v1/recipes/recommend", response_model=RecommendedRecipeResponse)
def recommend_recipe(req: RecipeRequest):
    try:
        commodities, _, allowed_units_map, _, _ = load_catalog(req.region_slug)
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal memuat data harga dari Supabase: {e}",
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
    authorization: str | None = Header(default=None),
):
    user_id = _extract_user_id(authorization)
    try:
        res = (
            get_supabase()
            .table("ai_reports")
            .insert(
                {
                    "user_id": user_id,
                    "recipe_title": payload.recipe_title,
                    "reason": payload.reason,
                    "notes": payload.notes,
                    "recipe_snapshot": payload.recipe_snapshot,
                }
            )
            .execute()
        )
        row = res.data[0]
        return {"id": str(row["id"]), "status": "received"}
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal menyimpan laporan AI: {e}",
        )