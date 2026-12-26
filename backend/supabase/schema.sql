-- 1. Master komoditas (kamus resmi untuk Gemini, Scraper, & Alergen)
CREATE TABLE IF NOT EXISTS public.commodities (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    siskaperbapo_name TEXT,                -- Nama cocok di tabel SISKAPERBAPO (NULL jika item warung lokal)
    category TEXT NOT NULL CHECK (category IN ('pokok', 'protein', 'sayur', 'bumbu', 'pelengkap')),
    market_unit TEXT NOT NULL,             -- kg, liter, bungkus, buah, ekor
    min_buy_qty NUMERIC(10, 2) NOT NULL DEFAULT 1,
    min_buy_unit TEXT NOT NULL DEFAULT 'unit',
    allergen_tags TEXT[] NOT NULL DEFAULT '{}',
    default_price_idr INT CHECK (default_price_idr > 0), -- Fallback jika data harian belum tersedia
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Jembatan konversi satuan resep <-> satuan pasar (inti akurasi Rupiah)
CREATE TABLE IF NOT EXISTS public.ingredient_units (
    id BIGSERIAL PRIMARY KEY,
    commodity_id TEXT NOT NULL REFERENCES public.commodities(id) ON DELETE CASCADE,
    recipe_unit TEXT NOT NULL,             -- gram, ml, butir, siung, sdm, sdt, ikat, bungkus, potong
    market_unit_factor NUMERIC(12, 6) NOT NULL CHECK (market_unit_factor > 0),
    UNIQUE (commodity_id, recipe_unit)
);

-- 3. Riwayat harga harian (bahan bakar kalkulator & training LightGBM)
CREATE TABLE IF NOT EXISTS public.daily_prices (
    id BIGSERIAL PRIMARY KEY,
    commodity_id TEXT NOT NULL REFERENCES public.commodities(id) ON DELETE CASCADE,
    price_date DATE NOT NULL,
    region_slug TEXT NOT NULL,             -- 'jatim_provinsi' atau slug kab/kota SISKAPERBAPO
    price_idr INT NOT NULL CHECK (price_idr > 0), -- Dilarang menyimpan angka 0
    source TEXT NOT NULL DEFAULT 'siskaperbapo',
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (commodity_id, price_date, region_slug)
);

CREATE INDEX IF NOT EXISTS idx_daily_prices_lookup
    ON public.daily_prices (commodity_id, region_slug, price_date DESC);

-- 4. Output prediksi LightGBM (diisi di fase ML nanti)
CREATE TABLE IF NOT EXISTS public.price_forecasts (
    id BIGSERIAL PRIMARY KEY,
    commodity_id TEXT NOT NULL REFERENCES public.commodities(id) ON DELETE CASCADE,
    region_slug TEXT NOT NULL,
    forecast_date DATE NOT NULL,
    target_horizon_days INT NOT NULL DEFAULT 7,
    predicted_delta_pct NUMERIC(7, 4) NOT NULL, -- contoh: 0.1250 = naik 12.5%
    predicted_price_idr INT NOT NULL CHECK (predicted_price_idr > 0),
    model_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (commodity_id, region_slug, forecast_date, target_horizon_days)
);

-- 5. Profil user (ON DELETE CASCADE untuk syarat Hapus Akun Play Store)
CREATE TABLE IF NOT EXISTS public.user_profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    display_name TEXT,
    daily_budget_idr INT NOT NULL DEFAULT 25000 CHECK (daily_budget_idr > 0),
    allergens TEXT[] NOT NULL DEFAULT '{}',
    cooking_tools TEXT[] NOT NULL DEFAULT '{rice_cooker}',
    region_slug TEXT NOT NULL DEFAULT 'jatim_provinsi',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Trigger otomatis buat baris user_profiles saat user baru daftar (email, Google, atau mode tamu)
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO public.user_profiles (id, display_name)
    VALUES (
        NEW.id,
        COALESCE(NEW.raw_user_meta_data ->> 'full_name', NEW.raw_user_meta_data ->> 'name', 'Tamu')
    )
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- 6. Daftar belanja tersimpan per user
CREATE TABLE IF NOT EXISTS public.shopping_list_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    recipe_title TEXT NOT NULL,
    commodity_id TEXT REFERENCES public.commodities(id) ON DELETE SET NULL,
    display_name TEXT NOT NULL,
    quantity NUMERIC(10, 2) NOT NULL,
    unit TEXT NOT NULL,
    estimated_cost_idr INT NOT NULL CHECK (estimated_cost_idr >= 0),
    is_in_fridge BOOLEAN NOT NULL DEFAULT FALSE,
    is_checked_bought BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Laporan konten AI (wajib kebijakan Generative AI Play Store)
CREATE TABLE IF NOT EXISTS public.ai_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    recipe_title TEXT NOT NULL,
    reason TEXT NOT NULL CHECK (
        reason IN ('takaran_tidak_akurat', 'alergen_lolos', 'harga_tidak_wajar', 'konten_tidak_pantas', 'lainnya')
    ),
    notes TEXT,
    recipe_snapshot JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Row Level Security (RLS)
ALTER TABLE public.commodities ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ingredient_units ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.daily_prices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.price_forecasts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.shopping_list_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_reports ENABLE ROW LEVEL SECURITY;

-- Katalog harga: baca publik, tulis hanya oleh backend secret key (BYPASSRLS)
CREATE POLICY "public_read_commodities" ON public.commodities FOR SELECT TO anon, authenticated USING (TRUE);
CREATE POLICY "public_read_units" ON public.ingredient_units FOR SELECT TO anon, authenticated USING (TRUE);
CREATE POLICY "public_read_prices" ON public.daily_prices FOR SELECT TO anon, authenticated USING (TRUE);
CREATE POLICY "public_read_forecasts" ON public.price_forecasts FOR SELECT TO anon, authenticated USING (TRUE);

-- Data pribadi: hanya pemilik akun
CREATE POLICY "own_profile_all" ON public.user_profiles
    FOR ALL TO authenticated USING (auth.uid() = id) WITH CHECK (auth.uid() = id);

CREATE POLICY "own_shopping_list_all" ON public.shopping_list_items
    FOR ALL TO authenticated USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- Laporan AI: user login / anonymous auth boleh kirim, tapi tidak bisa intip laporan orang lain
CREATE POLICY "insert_ai_report" ON public.ai_reports
    FOR INSERT TO authenticated WITH CHECK (user_id IS NULL OR auth.uid() = user_id);



-- Akses baca publik untuk katalog & harga (tidak bisa diubah oleh client)
GRANT SELECT ON TABLE
    public.commodities,
    public.ingredient_units,
    public.daily_prices,
    public.price_forecasts
TO anon, authenticated;

-- Akses data pribadi untuk user login & anonymous auth (dibatasi oleh RLS per uid)
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.user_profiles,
    public.shopping_list_items
TO authenticated;

-- User hanya boleh mengirim laporan AI (tidak bisa membaca laporan user lain)
GRANT INSERT ON TABLE public.ai_reports TO authenticated;

-- Akses penuh khusus backend FastAPI (sb_secret_... / service_role)
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.commodities,
    public.ingredient_units,
    public.daily_prices,
    public.price_forecasts,
    public.user_profiles,
    public.shopping_list_items,
    public.ai_reports
TO service_role;

-- Izin sequence untuk tabel dengan kolom BIGSERIAL (upsert harga & prediksi)
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO service_role;