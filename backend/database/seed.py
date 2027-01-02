import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

DB_URL = (os.getenv("DATABASE_DIRECT_URL") or os.getenv("DATABASE_URL") or "").strip()

# (id, display_name, siskaperbapo_name, category, market_unit, min_buy_qty, min_buy_unit, allergen_tags, default_price_idr)
COMMODITIES = [
    ("beras_medium", "Beras Putih Medium", "Beras Medium", "pokok", "kg", 1, "kg", [], 13500),
    ("beras_premium", "Beras Putih Premium", "Beras Premium", "pokok", "kg", 1, "kg", [], 15500),
    ("mie_instan", "Mie Instan", None, "pokok", "bungkus", 1, "bungkus", ["gluten"], 3500),
    ("kentang", "Kentang", "Kentang", "pokok", "kg", 0.25, "kg", [], 18000),
    ("telur_ayam_ras", "Telur Ayam Ras", "Telur Ayam Ras", "protein", "kg", 0.25, "kg", ["telur"], 27000),
    ("ayam_ras", "Daging Ayam Ras", "Daging Ayam Ras", "protein", "kg", 0.25, "kg", [], 36000),
    ("tahu_putih", "Tahu Putih", None, "protein", "bungkus", 1, "bungkus", ["kedelai"], 6000),
    ("tempe", "Tempe", None, "protein", "papan", 1, "papan", ["kedelai"], 5000),
    ("ikan_tongkol", "Ikan Tongkol", "Ikan Tongkol", "protein", "kg", 0.25, "kg", ["seafood", "ikan"], 30000),
    ("udang_segar", "Udang Segar", None, "protein", "kg", 0.25, "kg", ["seafood", "udang"], 75000),
    ("sarden_kaleng", "Sarden Kaleng Kecil", None, "protein", "kaleng", 1, "kaleng", ["seafood", "ikan"], 12000),
    ("sosis_ayam", "Sosis Ayam", None, "protein", "pack", 1, "pack", [], 15000),
    ("bakso_sapi", "Bakso Sapi", None, "protein", "pack", 1, "pack", [], 18000),
    ("sawi_hijau", "Sawi Hijau", None, "sayur", "ikat", 1, "ikat", [], 4000),
    ("kangkung", "Kangkung", None, "sayur", "ikat", 1, "ikat", [], 3500),
    ("wortel", "Wortel", "Wortel", "sayur", "kg", 0.25, "kg", [], 14000),
    ("kol_kubis", "Kol / Kubis", "Kol/Kubis", "sayur", "kg", 0.25, "kg", [], 10000),
    ("tomat", "Tomat Merah", "Tomat", "sayur", "kg", 0.25, "kg", [], 14000),
    ("bawang_merah", "Bawang Merah", "Bawang Merah", "bumbu", "kg", 0.1, "kg", [], 38000),
    ("bawang_putih", "Bawang Putih", "Bawang Putih", "bumbu", "kg", 0.1, "kg", [], 40000),
    ("cabai_rawit", "Cabai Rawit Merah", "Cabe Rawit", "bumbu", "kg", 0.05, "kg", [], 55000),
    ("cabai_merah", "Cabai Merah Keriting", "Cabe Merah Keriting", "bumbu", "kg", 0.1, "kg", [], 45000),
    ("garam_halus", "Garam Halus", "Garam Beryodium Halus", "bumbu", "bungkus", 1, "bungkus", [], 3500),
    ("gula_pasir", "Gula Pasir", "Gula Kristal Putih", "bumbu", "kg", 0.25, "kg", [], 17500),
    ("kacang_tanah", "Kacang Tanah", "Kacang Tanah", "pelengkap", "kg", 0.1, "kg", ["kacang"], 28000),
    ("minyak_goreng", "Minyak Goreng Kemasan", "Minyak Goreng Curah", "pelengkap", "liter", 1, "liter", [], 19000),
    ("kecap_manis", "Kecap Manis", None, "pelengkap", "sachet", 1, "sachet", ["kedelai", "gluten"], 2000),
    ("saus_tiram", "Saus Tiram", None, "pelengkap", "sachet", 1, "sachet", ["seafood", "kedelai"], 2500),
]

# (commodity_id, recipe_unit, market_unit_factor)
INGREDIENT_UNITS = [
    ("beras_medium", "gram", 0.001),
    ("beras_medium", "kg", 1.0),
    ("beras_medium", "cup", 0.18),
    ("beras_medium", "sdm", 0.015),
    ("beras_premium", "gram", 0.001),
    ("beras_premium", "kg", 1.0),
    ("beras_premium", "cup", 0.18),
    ("beras_premium", "sdm", 0.015),
    ("mie_instan", "bungkus", 1.0),
    ("kentang", "gram", 0.001),
    ("kentang", "kg", 1.0),
    ("kentang", "buah", 0.15),
    ("telur_ayam_ras", "butir", 0.06),
    ("telur_ayam_ras", "gram", 0.001),
    ("telur_ayam_ras", "kg", 1.0),
    ("ayam_ras", "gram", 0.001),
    ("ayam_ras", "kg", 1.0),
    ("ayam_ras", "potong", 0.12),
    ("tahu_putih", "bungkus", 1.0),
    ("tahu_putih", "potong", 0.1),
    ("tahu_putih", "buah", 0.1),
    ("tempe", "papan", 1.0),
    ("tempe", "potong", 0.1),
    ("tempe", "gram", 0.004),
    ("ikan_tongkol", "gram", 0.001),
    ("ikan_tongkol", "kg", 1.0),
    ("ikan_tongkol", "potong", 0.1),
    ("udang_segar", "gram", 0.001),
    ("udang_segar", "kg", 1.0),
    ("udang_segar", "ekor", 0.02),
    ("sarden_kaleng", "kaleng", 1.0),
    ("sarden_kaleng", "gram", 0.006452),
    ("sosis_ayam", "pack", 1.0),
    ("sosis_ayam", "buah", 0.166667),
    ("sosis_ayam", "batang", 0.166667),
    ("bakso_sapi", "pack", 1.0),
    ("bakso_sapi", "butir", 0.1),
    ("bakso_sapi", "buah", 0.1),
    ("sawi_hijau", "ikat", 1.0),
    ("sawi_hijau", "gram", 0.004),
    ("sawi_hijau", "batang", 0.125),
    ("kangkung", "ikat", 1.0),
    ("kangkung", "gram", 0.004),
    ("wortel", "gram", 0.001),
    ("wortel", "kg", 1.0),
    ("wortel", "buah", 0.1),
    ("kol_kubis", "gram", 0.001),
    ("kol_kubis", "kg", 1.0),
    ("kol_kubis", "lembar", 0.03),
    ("tomat", "gram", 0.001),
    ("tomat", "kg", 1.0),
    ("tomat", "buah", 0.08),
    ("bawang_merah", "gram", 0.001),
    ("bawang_merah", "kg", 1.0),
    ("bawang_merah", "siung", 0.006),
    ("bawang_merah", "butir", 0.006),
    ("bawang_putih", "gram", 0.001),
    ("bawang_putih", "kg", 1.0),
    ("bawang_putih", "siung", 0.005),
    ("cabai_rawit", "gram", 0.001),
    ("cabai_rawit", "kg", 1.0),
    ("cabai_rawit", "buah", 0.003),
    ("cabai_merah", "gram", 0.001),
    ("cabai_merah", "kg", 1.0),
    ("cabai_merah", "buah", 0.008),
    ("garam_halus", "bungkus", 1.0),
    ("garam_halus", "gram", 0.004),
    ("garam_halus", "sdt", 0.02),
    ("garam_halus", "sdm", 0.06),
    ("gula_pasir", "gram", 0.001),
    ("gula_pasir", "kg", 1.0),
    ("gula_pasir", "sdt", 0.004),
    ("gula_pasir", "sdm", 0.012),
    ("kacang_tanah", "gram", 0.001),
    ("kacang_tanah", "kg", 1.0),
    ("kacang_tanah", "sdm", 0.015),
    ("minyak_goreng", "liter", 1.0),
    ("minyak_goreng", "ml", 0.001),
    ("minyak_goreng", "sdm", 0.015),
    ("minyak_goreng", "sdt", 0.005),
    ("kecap_manis", "sachet", 1.0),
    ("kecap_manis", "sdm", 0.25),
    ("kecap_manis", "sdt", 0.083333),
    ("kecap_manis", "ml", 0.016667),
    ("saus_tiram", "sachet", 1.0),
    ("saus_tiram", "sdm", 0.65),
    ("saus_tiram", "sdt", 0.216667),
    ("saus_tiram", "ml", 0.043478),
]


def run_seed() -> None:
    if not DB_URL:
        raise RuntimeError(
            f"DATABASE_DIRECT_URL atau DATABASE_URL belum diisi di {ENV_PATH}"
        )

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO public.commodities (
                    id, display_name, siskaperbapo_name, category, market_unit,
                    min_buy_qty, min_buy_unit, allergen_tags, default_price_idr
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                """,
                COMMODITIES,
            )
            cur.executemany(
                """
                INSERT INTO public.ingredient_units (
                    commodity_id, recipe_unit, market_unit_factor
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (commodity_id, recipe_unit) DO NOTHING
                """,
                INGREDIENT_UNITS,
            )
            total_c = cur.execute("SELECT COUNT(*) FROM public.commodities").fetchone()[0]
            total_u = cur.execute("SELECT COUNT(*) FROM public.ingredient_units").fetchone()[0]
        conn.commit()

    print(f"Seed selesai -> commodities: {total_c} baris | ingredient_units: {total_u} baris")


if __name__ == "__main__":
    run_seed()