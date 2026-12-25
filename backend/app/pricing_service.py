from .db import get_supabase
from .schemas import RecipeOutput

SOURCE_LABELS = {
    "kaggle_pihps": "PIHPS (Dataset CSV)",
    "kaggle_datavidia": "Data Pangan (Dataset CSV)",
    "bapanas_csv": "Bapanas (Dataset CSV)",
    "estimasi_default": "Estimasi Default Yumagine",
}


def load_catalog(region_slug: str = "jatim_provinsi"):
    sb = get_supabase()
    commodities = {
        row["id"]: row
        for row in sb.table("commodities")
        .select("id, display_name, market_unit, allergen_tags, default_price_idr")
        .eq("is_active", True)
        .execute()
        .data
    }

    units: dict[tuple[str, str], float] = {}
    for row in (
        sb.table("ingredient_units")
        .select("commodity_id, recipe_unit, market_unit_factor")
        .execute()
        .data
    ):
        units[(row["commodity_id"], row["recipe_unit"].lower())] = float(
            row["market_unit_factor"]
        )

    # Ambil harga terbaru beserta kolom source per komoditas
    latest_prices: dict[str, tuple[int, str, str]] = {}
    price_rows = (
        sb.table("daily_prices")
        .select("commodity_id, price_idr, price_date, source")
        .eq("region_slug", region_slug)
        .order("price_date", desc=True)
        .limit(500)
        .execute()
        .data
    )
    for row in price_rows:
        cid = row["commodity_id"]
        if cid not in latest_prices:
            latest_prices[cid] = (
                int(row["price_idr"]),
                str(row["price_date"]),
                str(row.get("source") or "estimasi_default"),
            )

    return commodities, units, latest_prices


def enrich_and_check_recipe(
    recipe: RecipeOutput,
    user_allergens: list[str],
    owned_commodity_ids: set[str],
    region_slug: str = "jatim_provinsi",
) -> dict:
    commodities, units, latest_prices = load_catalog(region_slug)
    forbidden = {a.strip().lower() for a in user_allergens if a.strip()}

    items_out = []
    allergen_violations: set[str] = set()
    sources_used: set[str] = set()
    latest_dates: list[str] = []
    total_recipe_cost = 0
    to_buy_cost = 0

    for item in recipe.bahan:
        cid = item.komoditas_id.strip().lower()
        unit_key = item.satuan.strip().lower()
        meta = commodities.get(cid)

        # 1. Validasi alergen berbasis tag DB (bukan keyword substring)
        if meta:
            hit_tags = {t.lower() for t in (meta.get("allergen_tags") or [])} & forbidden
            allergen_violations.update(hit_tags)

        # 2. Tentukan harga terbaru + sumber aslinya (fallback ke default_price_idr)
        if cid in latest_prices:
            market_price, price_date, raw_source = latest_prices[cid]
            latest_dates.append(price_date)
        elif meta and meta.get("default_price_idr"):
            market_price, price_date, raw_source = (
                int(meta["default_price_idr"]),
                None,
                "estimasi_default",
            )
        else:
            market_price, price_date, raw_source = 0, None, "tidak_diketahui"

        if market_price > 0:
            sources_used.add(SOURCE_LABELS.get(raw_source, raw_source))

        factor = units.get((cid, unit_key), 0.0)
        estimated_cost = round(item.jumlah * factor * market_price)
        already_owned = cid in owned_commodity_ids

        total_recipe_cost += estimated_cost
        if not already_owned:
            to_buy_cost += estimated_cost

        items_out.append(
            {
                **item.model_dump(),
                "sudah_ada_di_kulkas": already_owned,
                "estimasi_biaya_idr": 0 if already_owned else estimated_cost,
                "biaya_nilai_asli_idr": estimated_cost,
                "harga_pasar_date": price_date,
                "sumber_harga_item": raw_source,
                "terkonversi": factor > 0 and market_price > 0,
            }
        )

    return {
        **recipe.model_dump(),
        "bahan": items_out,
        "total_biaya_resep_idr": total_recipe_cost,
        "total_perlu_dibeli_idr": to_buy_cost,
        "hemat_kulkas_idr": total_recipe_cost - to_buy_cost,
        "alergen_melanggar_db": sorted(allergen_violations),
        "sumber_harga": sorted(sources_used),
        "tanggal_harga_terbaru": max(latest_dates) if latest_dates else None,
    }