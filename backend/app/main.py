from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .routes import admin, applications, auth, favourites, pets, recommendations, shelters

app = FastAPI(title="PetLinker API", version="1.0.0", description="Database-first pet adoption management API")
settings = get_settings()
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin, "http://localhost:5173"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(pets.router, prefix="/api/pets", tags=["pets"])
app.include_router(applications.router, prefix="/api/applications", tags=["applications"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])
app.include_router(favourites.router, prefix="/api/favourites", tags=["favourites"])
app.include_router(recommendations.router, prefix="/api/recommendations", tags=["recommendations"])
app.include_router(shelters.router, prefix="/api/shelters", tags=["shelters"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "petlinker-api"}

