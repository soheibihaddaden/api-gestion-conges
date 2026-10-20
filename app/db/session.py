# Generator : type d'une fonction qui contient "yield" (elle produit des valeurs au lieu de return).
from collections.abc import Generator

# create_engine : crée l'objet qui gère les connexions vers la base de données.
from sqlalchemy import create_engine
# Session : "espace de travail" avec la base (requêtes, ajouts, transaction en cours).
# sessionmaker : fabrique qui crée des Session déjà configurées.
from sqlalchemy.orm import Session, sessionmaker

# L'objet settings contient l'URL de la base (lue depuis .env).
from app.core.config import settings

# L'engine maintient un "pool" de connexions réutilisables vers PostgreSQL
# (ouvrir une connexion coûte cher, on les garde donc ouvertes pour les réutiliser).
# Créer l'engine ne se connecte pas encore : la 1re connexion a lieu à la 1re requête.
# pool_pre_ping=True : teste qu'une connexion du pool est encore vivante avant de l'utiliser
# (évite une erreur si PostgreSQL a redémarré entre-temps).
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)

# Fabrique de sessions, toutes reliées à notre engine.
# Par défaut, une session ne valide rien toute seule : il faut appeler db.commit().
SessionLocal = sessionmaker(bind=engine)


# Dépendance FastAPI : fournit une session de base de données à chaque requête HTTP.
# Generator[Session, None, None] = "produit une Session" (les deux None ne nous servent pas ici).
def get_db() -> Generator[Session, None, None]:
    # Le bloc "with" ferme la session à la sortie, même si une erreur survient.
    # Fermer une session annule (rollback) tout ce qui n'a pas été commité.
    with SessionLocal() as db:
        # yield "prête" la session à la route. Le code situé après le yield (ici, la sortie
        # du with) s'exécute une fois que la route a fini son travail.
        yield db
