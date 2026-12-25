from pydantic import BaseModel, Field


class RecipeRequest(BaseModel):
    budget_rupiah: int = Field(gt=0, examples=[25000])
    bahan_tersedia: list[str] = Field(
        default_factory=list, examples=[["beras", "telur"]]
    )
    alergen: list[str] = Field(
        default_factory=list, examples=[["kacang", "seafood"]]
    )
    alat_masak: list[str] = Field(default_factory=lambda: ["rice_cooker"])
    jumlah_porsi: int = Field(default=1, ge=1, le=10)


class IngredientItem(BaseModel):
    komoditas_id: str  # Diselaraskan dengan ID tabel harga saat masuk fase DB
    nama_tampil: str
    jumlah: float
    satuan: str


class RecipeOutput(BaseModel):
    judul: str
    estimasi_menit: int
    alat_wajib: list[str]
    bahan: list[IngredientItem]
    alergen_terdeteksi: list[str]
    langkah_masak: list[str]