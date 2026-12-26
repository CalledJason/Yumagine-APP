import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from .schemas import RecipeOutput, RecipeRequest

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

api_key = os.getenv("GEMINI_API_KEY", "").strip()
if not api_key:
    raise RuntimeError(
        f"GEMINI_API_KEY belum diisi atau file tidak ditemukan di: {ENV_PATH}"
    )

# SDK google-genai v3 default ke endpoint v1 -> wajib ID model eksplisit (bukan -latest)
# gemini-3.5-flash-lite mendeprekasi temperature, top_p, dan top_k
MODEL_ID = "gemini-3.5-flash-lite"

_client = genai.Client(api_key=api_key)

BASE_SYSTEM_INSTRUCTION = """
Kamu adalah asisten dapur hemat untuk mahasiswa dan anak kos di Indonesia.
Aturan wajib:
1. Susun 1 resep praktis yang HANYA memakai alat masak milik pengguna.
2. Pilih bahan HANYA dari daftar komoditas resmi di bawah dan gunakan persis nilai `komoditas_id` serta salah satu `satuan` yang tercantum untuk bahan tersebut.
3. JANGAN gunakan bahan apa pun yang termasuk dalam daftar alergi pengguna maupun turunannya (termasuk bumbu seperti saus tiram atau terasi untuk alergi seafood).
4. Utamakan bahan yang sudah tersedia di kulkas pengguna agar biaya belanja minimal.
5. Jangan mencantumkan angka harga Rupiah di dalam output — perhitungan harga dilakukan terpisah oleh server.
6. Isi `alergen_terdeteksi` dengan tag alergen yang ada pada bahan terpilih (kosongkan jika tidak ada).
7. Tulis `langkah_masak` singkat, jelas, dan berurutan dalam Bahasa Indonesia.
"""


def generate_recipe(
    req: RecipeRequest,
    catalog_guide: str,
    correction_note: str | None = None,
) -> RecipeOutput:
    system_instruction = (
        f"{BASE_SYSTEM_INSTRUCTION.strip()}\n\n"
        f"DAFTAR KOMODITAS RESMI (id | satuan valid):\n{catalog_guide}"
    )

    prompt = (
        f"Target anggaran belanja: Rp {req.budget_rupiah} untuk {req.jumlah_porsi} porsi.\n"
        f"Bahan yang sudah ada di kulkas: {', '.join(req.bahan_tersedia) or 'tidak ada'}.\n"
        f"Alergen yang WAJIB dihindari: {', '.join(req.alergen) or 'tidak ada'}.\n"
        f"Alat masak tersedia: {', '.join(req.alat_masak)}."
    )
    if correction_note:
        prompt += f"\n\nPERBAIKAN WAJIB: {correction_note}"

    interaction = _client.interactions.create(
        model=MODEL_ID,
        input=prompt,
        system_instruction=system_instruction,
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