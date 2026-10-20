# DeclarativeBase : classe fournie par SQLAlchemy 2.0 pour déclarer des modèles (= des tables).
from sqlalchemy.orm import DeclarativeBase


# Classe mère commune à TOUS nos modèles.
# Chaque classe qui hérite de Base est automatiquement enregistrée dans Base.metadata,
# le "catalogue" de toutes les tables. Base.metadata.create_all() s'en sert pour créer les tables.
class Base(DeclarativeBase):
    # "pass" = corps vide : on n'ajoute rien, on veut juste une classe mère propre au projet.
    pass
