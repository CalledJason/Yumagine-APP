from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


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


# Skema ketat yang dikembalikan langsung oleh Gemini API
class IngredientItem(BaseModel):
    komoditas_id: str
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


class CommodityPricePoint(BaseModel):
    price_date: str
    price_idr: int
    source: str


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


# --- Profil Pengguna ---
class UserProfileResponse(BaseModel):
    id: str
    display_name: str | None = None
    daily_budget_idr: int
    allergens: list[str]
    cooking_tools: list[str]
    region_slug: str
    updated_at: str


class UserProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    daily_budget_idr: int | None = Field(default=None, gt=0, le=10_000_000)
    allergens: list[str] | None = None
    cooking_tools: list[str] | None = None
    region_slug: str | None = Field(default=None, min_length=1, max_length=64)


# --- Daftar Belanja ---
class ShoppingListItemCreate(BaseModel):
    recipe_title: str = Field(min_length=1, max_length=200)
    commodity_id: str | None = Field(default=None, max_length=100)
    display_name: str = Field(min_length=1, max_length=150)
    quantity: float = Field(gt=0)
    unit: str = Field(min_length=1, max_length=50)
    estimated_cost_idr: int = Field(ge=0)
    is_in_fridge: bool = False


class ShoppingListFromRecipeRequest(BaseModel):
    recipe_title: str = Field(min_length=1, max_length=200)
    items: list[ShoppingListItemCreate] = Field(min_length=1)
    include_in_fridge: bool = False


class ShoppingListItemUpdate(BaseModel):
    is_in_fridge: bool | None = None
    is_checked_bought: bool | None = None
    quantity: float | None = Field(default=None, gt=0)
    estimated_cost_idr: int | None = Field(default=None, ge=0)


class ShoppingListItemResponse(BaseModel):
    id: UUID
    recipe_title: str
    commodity_id: str | None = None
    display_name: str
    quantity: float
    unit: str
    estimated_cost_idr: int
    is_in_fridge: bool
    is_checked_bought: bool
    created_at: str


class ShoppingListSummaryResponse(BaseModel):
    items: list[ShoppingListItemResponse]
    total_items: int
    bought_items: int
    total_estimated_cost_idr: int
    total_remaining_cost_idr: int


# --- Hapus Akun ---
class DeleteAccountResponse(BaseModel):
    deleted: bool
    message: str