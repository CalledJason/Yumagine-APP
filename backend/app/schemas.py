from pydantic import BaseModel, Field
from typing import Any, Literal


class RecipeRequest(BaseModel):
    budget_rupiah: int = Field(gt=0, examples=[25000])
    bahan_tersedia: list[str] = Field(
        default_factory=list, examples=[["beras_medium", "telur_ayam_ras"]]
    )
    alergen: list[str] = Field(
        default_factory=list, examples=[["kacang", "seafood"]]
    )
    alat_masak: list[str] = Field(default_factory=lambda: ["rice_cooker"])
    jumlah_porsi: int = Field(default=1, ge=1, le=10)
    region_slug: str = Field(default="jatim_provinsi", min_length=1, max_length=64)


class IngredientItem(BaseModel):
    komoditas_id: str  # Diselaraskan dengan ID tabel harga saat masuk fase DB
    nama_tampil: str
    jumlah: float = Field(gt=0)
    satuan: str


class RecipeOutput(BaseModel):
    judul: str
    estimasi_menit: int = Field(gt=0)
    alat_wajib: list[str]
    bahan: list[IngredientItem]
    alergen_terdeteksi: list[str]
    langkah_masak: list[str]


# Skema prediksi 7 hari dari LightGBM (tabel price_forecasts)
class PriceForecastInfo(BaseModel):
    target_horizon_days: int
    predicted_delta_pct: float
    predicted_price_idr: int
    trend: Literal["naik", "turun", "stabil"]
    forecast_date: str
    model_version: str


class EnrichedIngredient(IngredientItem):
    sudah_ada_di_kulkas: bool
    estimasi_biaya_idr: int
    biaya_nilai_asli_idr: int
    harga_pasar_date: str | None = None
    sumber_harga_item: str
    terkonversi: bool
    prediksi_7_hari: PriceForecastInfo | None = None


class RecommendedRecipeResponse(BaseModel):
    judul: str
    estimasi_menit: int
    jumlah_porsi: int
    alat_wajib: list[str]
    bahan: list[EnrichedIngredient]
    alergen_terdeteksi: list[str]
    alergen_melanggar_db: list[str]
    langkah_masak: list[str]
    total_biaya_resep_idr: int
    biaya_per_porsi_idr: int
    total_perlu_dibeli_idr: int
    hemat_kulkas_idr: int
    budget_rupiah: int
    sisa_budget_idr: int
    melebihi_budget: bool
    sumber_harga: list[str]
    tanggal_harga_terbaru: str | None = None
    peringatan_harga_naik: list[str]


class CommodityItemResponse(BaseModel):
    id: str
    display_name: str
    category: str
    market_unit: str
    min_buy_qty: float
    min_buy_unit: str
    allergen_tags: list[str]
    allowed_units: list[str]
    latest_price_idr: int | None = None
    price_date: str | None = None
    source: str
    source_label: str
    prediksi_7_hari: PriceForecastInfo | None = None


class AiReportRequest(BaseModel):
    recipe_title: str = Field(min_length=1, max_length=200)
    reason: Literal[
        "takaran_tidak_akurat",
        "alergen_lolos",
        "harga_tidak_wajar",
        "konten_tidak_pantas",
        "lainnya",
    ]
    notes: str | None = Field(default=None, max_length=1000)
    recipe_snapshot: dict[str, Any] | None = None


class AiReportResponse(BaseModel):
    id: str
    status: str