from fastapi import FastAPI, HTTPException

from .gemini_service import generate_recipe
from .schemas import RecipeOutput, RecipeRequest

app = FastAPI(title="Yumagine API", version="0.1.0")


@app.get("/")
def root():
    return {
        "service": "Yumagine API",
        "status": "ok",
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/v1/recipes/recommend", response_model=RecipeOutput)
def recommend_recipe(req: RecipeRequest):
    try:
        return generate_recipe(req)
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Gagal memanggil Gemini API: {e}",
        )