import time
from typing import Any
from .db import get_supabase
from .schemas import RecipeOutput

SOURCE_LABELS = {
    "kaggle_pihps": "PIHPS (Dataset CSV)",
    "kaggle_datavidia": "Data Pangan (Dataset CSV)",
    "bapanas_csv": "Bapanas (Dataset CSV)",
    "estimasi_default": "Estimasi Default Yumagine",
    "tidak_diketahui": "Tidak Diketahui",
}

UNIT_ALIASES = {
    "gr": "gram",
    "g": "gram",
    "ml.": "ml",
    "l": "liter",
    "lt": "liter",
    "btr": "butir",
    "bks": "bungkus",
    "scht": "sachet",
}

TREND_TRESHOLD = 0.01
CACHE_TTL_SECONDS = 300

_CATALOG_CACHE: dict[str, tuple[float, tuple]] = {}


def compute_trend(delta_pct: float) -> str:
    if delta_pct > TREND_THRESHOLD:
        return "naik"
    if delta_pct < -TREND_THRESHOLD:
        return "turun"
    return "stabil"


def clear_catalog_cache() -> None:
    _CATALOG_CACHE.clear()


def load_catalog(region_slug: str = "jatim_provinsi", use_cache: bool = True):
    now = time.monotonic()
    if use_cache and region_slug in _CATALOG_CACHE:
        cached_at, payload = _CATALOG_CACHE[region_slug]
        if now - cached_at < CACHE_TTL_SECONDS:
            return payload

    sb = get_supabase()
    commodities: dict[str, dict[str, Any]] = {
        row["id"]: row
        for row in sb.table("commodities")
        .select(
            "id, display_name, category, market_unit, min_buy_qty, "
            "min_buy_unit, allergen_tags, default_price_idr"
        )
        .eq("is_active", True)
        .execute()
        .data
    }

    units: dict[tuple[str, str], float] = {}
    allowed_units_map: dict[str, list[str]] = {}
    for row in (
        sb.table("ingredient_units")
        .select("commodity_id, recipe_unit, market_unit_factor")
        .execute()
        .data
    ):
        cid = row["commodity_id"]
        unit_key = str(row["recipe_unit"]).strip().lower()
        units[(cid, unit_key)] = float(row["market_unit_factor"])
        allowed_units_map.setdefault(cid, []).append(unit_key)


    for cid in allowed_units_map:
        allowed_units_map[cid].sort()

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

    # Ambil prediksi 7 hari terbaru per komoditas
    latest_forecasts: dict[str, dict[str, Any]] = {}
    forecast_rows = (
        sb.table("price_forecasts")
        .select(
            "commodity_id, forecast_date, target_horizon_days, "
            "predicted_delta_pct, predicted_price_idr, model_version"
        )
        .eq("region_slug", region_slug)
        .eq("target_horizon_days", 7)
        .order("forecast_date", desc=True)
        .limit(200)
        .execute()
        .data
    )
    for row in forecast_rows:
        cid = row["commodity_id"]
        if cid not in latest_forecasts:
            delta = float(row["predicted_delta_pct"])
            latest_forecasts[cid] = {
                "target_horizon_days": int(row["target_horizon_days"]),
                "predicted_delta_pct": delta,
                "predicted_price_idr": int(row["predicted_price_idr"]),
                "trend": compute_trend(delta),
                "forecast_date": str(row["forecast_date"]),
                "model_version": str(row["model_version"]),
            }

    payload = (commodities, units, allowed_units_map, latest_prices, latest_forecasts)
    _CATALOG_CACHE[region_slug] = (now, payload)
    return payload


def build_catalog_prompt_lines(
    commodities: dict[str, dict[str, Any]],
    allowed_units_map: dict[str, list[str]],
) -> str:
    lines = []
    for cid in sorted(commodities):
        meta = commodities[cid]
        units_list = ", ".join(allowed_units_map.get(cid, [])) or "tidak_ada"
        tags = meta.get("allergen_tags") or []
        tag_note = f" | alergen: {', '.join(tags)}" if tags else ""
        lines.append(f"- {cid} ({meta['display_name']}) | satuan: {units_list}{tag_note}")
    return "\n".join(lines)


def resolve_owned_ids(
    raw_items: list[str],
    commodities: dict[str, dict[str, Any]],
) -> set[str]:
    by_display_name = {
        meta["display_name"].strip().lower(): cid for cid, meta in commodities.items()
    }
    resolved: set[str] = set()
    for raw in raw_items:
        key = raw.strip().lower()
        if not key:
            continue
        if key in commodities:
            resolved.add(key)
        elif key in by_display_name:
            resolved.add(by_display_name[key])
        else:
            # Cocokkan substring hanya jika hasilnya unik agar tidak salah menandai ganda
            matches = [cid for name, cid in by_display_name.items() if key in name]
            if len(matches) == 1:
                resolved.add(matches[0])
    return resolved


def list_commodities_with_prices(region_slug: str = "jatim_provinsi") -> list[dict]:
    commodities, _, allowed_units_map, latest_prices, latest_forecasts = load_catalog(
        region_slug
    )
    items = []
    for cid in sorted(commodities):
        meta = commodities[cid]
        if cid in latest_prices:
            price, price_date, raw_source = latest_prices[cid]
        elif meta.get("default_price_idr"):
            price, price_date, raw_source = (
                int(meta["default_price_idr"]),
                None,
                "estimasi_default",
            )
        else:
            price, price_date, raw_source = None, None, "tidak_diketahui"

        items.append(
            {
                "id": cid,
                "display_name": meta["display_name"],
                "category": meta["category"],
                "market_unit": meta["market_unit"],
                "min_buy_qty": float(meta["min_buy_qty"]),
                "min_buy_unit": meta["min_buy_unit"],
                "allergen_tags": list(meta.get("allergen_tags") or []),
                "allowed_units": list(allowed_units_map.get(cid, [])),
                "latest_price_idr": price,
                "price_date": price_date,
                "source": raw_source,
                "source_label": SOURCE_LABELS.get(raw_source, raw_source),
                "prediksi_7_hari": latest_forecasts.get(cid),
            }
        )
    return items


def enrich_and_check_recipe(
    recipe: RecipeOutput,
    user_allergens: list[str],
    owned_commodity_ids: set[str],
    budget_rupiah: int,
    jumlah_porsi: int,
    region_slug: str = "jatim_provinsi",
) -> dict:
    commodities, units, _, latest_prices, latest_forecasts = load_catalog(region_slug)
    forbidden = {a.strip().lower() for a in user_allergens if a.strip()}

    items_out = []
    allergen_violations: set[str] = set()
    sources_used: set[str] = set()
    latest_dates: list[str] = []
    price_alerts: list[str] = []
    total_recipe_cost = 0
    to_buy_cost = 0

    for item in recipe.bahan:
        cid = item.komoditas_id.strip().lower()
        raw_unit = item.satuan.strip().lower()
        unit_key = UNIT_ALIASES.get(raw_unit, raw_unit)
        meta = commodities.get(cid)

        # 1. Validasi alergen berbasis tag DB (tanpa keyword dictionary statis)
        if meta:
            hit_tags = {t.lower() for t in (meta.get("allergen_tags") or [])} & forbidden
            allergen_violations.update(hit_tags)

        # 2. Harga terbaru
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

        forecast = latest_forecasts.get(cid)
        if forecast and forecast["trend"] == "naik":
            pct = forecast["predicted_delta_pct"] * 100
            label = meta["display_name"] if meta else item.nama_tampil
            price_alerts.append(
                f"{label} diprediksi naik ~{pct:.1f}% dalam 7 hari."
            )

        items_out.append(
            {
                "komoditas_id": cid,
                "nama_tampil": item.nama_tampil,
                "jumlah": item.jumlah,
                "satuan": item.satuan,
                "sudah_ada_di_kulkas": already_owned,
                "estimasi_biaya_idr": 0 if already_owned else estimated_cost,
                "biaya_nilai_asli_idr": estimated_cost,
                "harga_pasar_date": price_date,
                "sumber_harga_item": raw_source,
                "terkonversi": factor > 0 and market_price > 0,
                "prediksi_7_hari": forecast,
            }
        )

    return {
        "judul": recipe.judul,
        "estimasi_menit": recipe.estimasi_menit,
        "jumlah_porsi": jumlah_porsi,
        "alat_wajib": recipe.alat_wajib,
        "bahan": items_out,
        "alergen_terdeteksi": sorted(set(recipe.alergen_terdeteksi)),
        "langkah_masak": recipe.langkah_masak,
        "total_biaya_resep_idr": total_recipe_cost,
        "total_perlu_dibeli_idr": to_buy_cost,
        "biaya_per_porsi_idr": round(total_recipe_cost / jumlah_porsi),
        "hemat_kulkas_idr": total_recipe_cost - to_buy_cost,
        "alergen_melanggar_db": sorted(allergen_violations),
        "budget_rupiah": budget_rupiah,
        "sisa_budget_idr": budget_rupiah - to_buy_cost,
        "melebihi_budget": to_buy_cost > budget_rupiah,
        "sumber_harga": sorted(sources_used),
        "tanggal_harga_terbaru": max(latest_dates) if latest_dates else None,
        "peringatan_harga_naik": list(dict.fromkeys(price_alerts)),
    }