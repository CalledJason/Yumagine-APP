INSERT INTO public.commodities
    (id, display_name, siskaperbapo_name, category, market_unit, min_buy_qty, min_buy_unit, allergen_tags, default_price_idr)
VALUES
    -- Pokok
    ('beras_medium', 'Beras Putih Medium', 'Beras Medium', 'pokok', 'kg', 0.25, 'kg', '{}', 13106),
    ('beras_premium', 'Beras Putih Premium', 'Beras Premium', 'pokok', 'kg', 0.25, 'kg', '{}', 15167),
    ('tepung_terigu', 'Tepung Terigu', 'Tepung Terigu', 'pokok', 'kg', 0.25, 'kg', '{gluten}', 11818),
    ('kentang', 'Kentang', 'Kentang', 'pokok', 'kg', 0.25, 'kg', '{}', 17031),
    ('mie_instan', 'Mie Instan', 'Indomie Rasa Kari Ayam', 'pokok', 'bungkus', 1, 'bungkus', '{gluten}', 3230),

    -- Protein
    ('telur_ayam_ras', 'Telur Ayam Ras', 'Telur Ayam Ras', 'protein', 'kg', 0.25, 'kg', '{telur}', 26551),
    ('daging_ayam_ras', 'Daging Ayam Ras', 'Daging Ayam Ras', 'protein', 'kg', 0.25, 'kg', '{}', 37131),
    ('ikan_tongkol', 'Ikan Tongkol', 'Ikan Tongkol', 'protein', 'kg', 0.25, 'kg', '{seafood,ikan}', 35304),
    ('ikan_bandeng', 'Ikan Bandeng', 'Ikan Bandeng', 'protein', 'kg', 0.50, 'kg', '{seafood,ikan}', 36140),
    ('kacang_tanah', 'Kacang Tanah', 'Kacang Tanah', 'protein', 'kg', 0.10, 'kg', '{kacang}', 40286),
    ('kacang_hijau', 'Kacang Hijau', 'Kacang Hijau', 'protein', 'kg', 0.25, 'kg', '{}', 26755),
    ('tahu_putih', 'Tahu Putih', NULL, 'protein', 'bungkus', 1, 'bungkus', '{kedelai}', 5000),
    ('tempe', 'Tempe Papan', NULL, 'protein', 'papan', 1, 'papan', '{kedelai}', 6000),

    -- Sayur
    ('kol', 'Kol / Kubis', 'Kol/kubis', 'sayur', 'kg', 0.25, 'kg', '{}', 12493),
    ('tomat', 'Tomat', 'Tomat', 'sayur', 'kg', 0.25, 'kg', '{}', 16672),
    ('wortel', 'Wortel', 'Wortel', 'sayur', 'kg', 0.25, 'kg', '{}', 16775),
    ('buncis', 'Buncis', 'Buncis', 'sayur', 'kg', 0.25, 'kg', '{}', 13891),
    ('sawi_hijau', 'Sawi Hijau', NULL, 'sayur', 'ikat', 1, 'ikat', '{}', 4000),

    -- Bumbu & Minyak
    ('bawang_merah', 'Bawang Merah', 'Bawang Merah', 'bumbu', 'kg', 0.10, 'kg', '{}', 31387),
    ('bawang_putih', 'Bawang Putih', 'Bawang Putih', 'bumbu', 'kg', 0.10, 'kg', '{}', 27970),
    ('cabe_rawit_merah', 'Cabai Rawit Merah', 'Cabe Rawit Merah', 'bumbu', 'kg', 0.05, 'kg', '{}', 60904),
    ('cabe_merah_keriting', 'Cabai Merah Keriting', 'Cabe Merah Keriting', 'bumbu', 'kg', 0.05, 'kg', '{}', 66730),
    ('minyak_goreng', 'Minyak Goreng Kemasan', 'Minyak Goreng Kemasan Sederhana', 'bumbu', 'liter', 0.50, 'liter', '{}', 18866),
    ('gula_pasir', 'Gula Pasir', 'Gula Kristal Putih', 'bumbu', 'kg', 0.25, 'kg', '{}', 18114),
    ('garam_halus', 'Garam Halus', 'Garam Beryodium Halus', 'bumbu', 'bungkus', 1, 'bungkus', '{}', 9360),
    ('kecap_manis', 'Kecap Manis', NULL, 'bumbu', 'sachet', 1, 'sachet', '{kedelai,gluten}', 2000),
    ('saus_tiram', 'Saus Tiram', NULL, 'bumbu', 'sachet', 1, 'sachet', '{seafood}', 3000),
    ('terasi', 'Terasi Udang', NULL, 'bumbu', 'sachet', 1, 'sachet', '{seafood}', 1000)
ON CONFLICT (id) DO NOTHING;

-- Konversi satuan resep -> fraksi market_unit
INSERT INTO public.ingredient_units (commodity_id, recipe_unit, market_unit_factor)
VALUES
    -- Konversi berat (gram -> kg)
    ('beras_medium', 'gram', 0.001), ('beras_medium', 'kg', 1.0),
    ('beras_premium', 'gram', 0.001), ('beras_premium', 'kg', 1.0),
    ('tepung_terigu', 'gram', 0.001), ('tepung_terigu', 'sdm', 0.015),
    ('kentang', 'gram', 0.001), ('kentang', 'buah', 0.150),
    ('mie_instan', 'bungkus', 1.0),

    -- Telur (1 butir rata-rata +-60 gram = 0.06 kg)
    ('telur_ayam_ras', 'gram', 0.001), ('telur_ayam_ras', 'butir', 0.060), ('telur_ayam_ras', 'kg', 1.0),
    ('daging_ayam_ras', 'gram', 0.001), ('daging_ayam_ras', 'potong', 0.100),
    ('ikan_tongkol', 'gram', 0.001), ('ikan_tongkol', 'potong', 0.080),
    ('ikan_bandeng', 'gram', 0.001), ('ikan_bandeng', 'ekor', 0.250),
    ('kacang_tanah', 'gram', 0.001), ('kacang_tanah', 'sdm', 0.015),
    ('kacang_hijau', 'gram', 0.001),
    ('tahu_putih', 'bungkus', 1.0), ('tahu_putih', 'potong', 0.200),
    ('tempe', 'papan', 1.0), ('tempe', 'potong', 0.125),

    -- Sayur
    ('kol', 'gram', 0.001), ('kol', 'lembar', 0.040),
    ('tomat', 'gram', 0.001), ('tomat', 'buah', 0.080),
    ('wortel', 'gram', 0.001), ('wortel', 'buah', 0.100),
    ('buncis', 'gram', 0.001),
    ('sawi_hijau', 'ikat', 1.0), ('sawi_hijau', 'gram', 0.004),

    -- Bumbu & Minyak
    ('bawang_merah', 'gram', 0.001), ('bawang_merah', 'siung', 0.008),
    ('bawang_putih', 'gram', 0.001), ('bawang_putih', 'siung', 0.005),
    ('cabe_rawit_merah', 'gram', 0.001), ('cabe_rawit_merah', 'buah', 0.003),
    ('cabe_merah_keriting', 'gram', 0.001), ('cabe_merah_keriting', 'buah', 0.005),
    ('minyak_goreng', 'ml', 0.001), ('minyak_goreng', 'sdm', 0.015), ('minyak_goreng', 'liter', 1.0),
    ('gula_pasir', 'gram', 0.001), ('gula_pasir', 'sdm', 0.012), ('gula_pasir', 'sdt', 0.004),
    ('garam_halus', 'gram', 0.001), ('garam_halus', 'sdt', 0.005),
    ('kecap_manis', 'sachet', 1.0), ('kecap_manis', 'sdm', 0.250),
    ('saus_tiram', 'sachet', 1.0), ('saus_tiram', 'sdm', 0.500),
    ('terasi', 'sachet', 1.0), ('terasi', 'sdt', 0.500)
ON CONFLICT (commodity_id, recipe_unit) DO NOTHING;