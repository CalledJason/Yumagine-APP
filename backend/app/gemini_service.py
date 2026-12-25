import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from .schemas import RecipeOutput, RecipeRequest

# Load backend/.env relatif terhadap file ini agar aman dijalankan dari folder mana saja
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

api_key = os.getenv("GEMINI_API_KEY", "").strip()
if not api_key:
    raise RuntimeError(
        f"GEMINI_API_KEY belum diisi atau file tidak ditemukan di: {ENV_PATH}"
    )

# SDK google-genai v3 memakai default endpoint v1 -> wajib ID model eksplisit (bukan -latest)
# gemini-3.5-flash-lite mendeprekasi temperature, top_p, dan top_k
MODEL_ID = "gemini-3.5-flash-lite"

_client = genai.Client(api_key=api_key)

SYSTEM_INSTRUCTION = """
Kamu adalah asisten dapur hemat untuk mahasiswa dan anak kos di Indonesia.
Aturan wajib:
1. Susun 1 resep praktis yang HANYA memakai alat masak milik pengguna.
2. JANGAN gunakan bahan apa pun yang termasuk dalam daftar alergi pengguna maupun turunannya (mis. alergi seafood: hindari udang, terasi, saus tiram, ebi, petis).
3. Utamakan bahan yang sudah dimiliki pengguna agar biaya belanja minimal.
4. Jangan mencantumkan angka harga Rupiah di dalam output — perhitungan harga dilakukan terpisah oleh server.
5. Gunakan komoditas_id format snake_case huruf kecil (contoh: beras_putih, telur_ayam_ras, tahu_putih, sawi_hijau).
"""


def generate_recipe(req: RecipeRequest) -> RecipeOutput:
    prompt = (
        f"Target anggaran belanja: Rp {req.budget_rupiah} untuk {req.jumlah_porsi} porsi.\n"
        f"Bahan yang sudah ada di kulkas: {', '.join(req.bahan_tersedia) or 'tidak ada'}.\n"
        f"Alergen yang WAJIB dihindari: {', '.join(req.alergen) or 'tidak ada'}.\n"
        f"Alat masak tersedia: {', '.join(req.alat_masak)}."
    )

    interaction = _client.interactions.create(
        model=MODEL_ID,
        input=prompt,
        system_instruction=SYSTEM_INSTRUCTION,
        store=False,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": RecipeOutput.model_json_schema(),
        },
    )
    if not interaction.output_text:
        raise ValueError("Gemini API mengembalikan respons kosong.")
    return RecipeOutput.model_validate_json(interaction.output_text)