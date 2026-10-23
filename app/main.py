# Point d'entrée de l'application, lancé par uvicorn ("app.main:app").

from contextlib import asynccontextmanager

from fastapi import FastAPI

# Les modules de routes (chacun contient un objet "router").
from app.api.routes import auth, leave_requests, users
from app.core.config import settings
from app.db.init_db import init_db
from app.db.session import engine


# Code exécuté au démarrage (avant yield) et à l'arrêt (après yield) du serveur.
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Démarrage : tables + premier compte RH.
    init_db()
    yield
    # Arrêt : fermeture des connexions du pool.
    engine.dispose()


# L'application ; titre, description et version apparaissent dans Swagger (/docs).
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="API REST de gestion des congés : employés, demandes, validation par le manager, solde de jours.",
    version="1.0.0",
    lifespan=lifespan,
)

# Branchement des routeurs sur l'application.
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(leave_requests.router)


# Route de santé : vérifier que l'API répond.
@app.get("/health", tags=["Santé"])
def health() -> dict[str, str]:
    return {"status": "ok"}
