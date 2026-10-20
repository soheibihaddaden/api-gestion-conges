# Module de configuration : toutes les valeurs réglables de l'application sont réunies ici.
# (Même principe que dans le projet de gestion de stock.)

# BaseSettings : modèle Pydantic qui lit ses valeurs dans les variables d'environnement et le .env.
from pydantic_settings import BaseSettings, SettingsConfigDict


# Chaque attribut = un paramètre, lu dans la variable d'environnement du même nom.
class Settings(BaseSettings):
    # Réglages de lecture : fichier .env en UTF-8, variables inconnues ignorées (ex. POSTGRES_USER).
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Titre affiché dans la documentation Swagger.
    PROJECT_NAME: str = "API de demandes de congés"
    # URL de connexion PostgreSQL (valeur par défaut = développement local, port 5434).
    DATABASE_URL: str = "postgresql+psycopg://conges:conges_password@localhost:5434/conges_db"
    # Clé de signature des JWT (à remplacer en production via .env).
    SECRET_KEY: str = "dev-secret-key-a-remplacer-en-production-0123456789abcdef"
    # Algorithme de signature des JWT.
    ALGORITHM: str = "HS256"
    # Durée de vie d'un token, en minutes.
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    # Compte RH créé au démarrage (None = ne rien créer).
    FIRST_HR_EMAIL: str | None = None
    FIRST_HR_PASSWORD: str | None = None
    # Solde de congés (en jours ouvrés) donné à un nouvel employé si les RH n'en précisent pas.
    DEFAULT_LEAVE_BALANCE: int = 25


# Instance unique importée partout : from app.core.config import settings
settings = Settings()
