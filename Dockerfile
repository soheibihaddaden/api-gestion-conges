# Dockerfile : la "recette" pour construire l'image Docker de l'API.
# Une IMAGE est un modèle figé (système + Python + dépendances + code) ;
# un CONTENEUR est une image en cours d'exécution.
# Chaque instruction crée une "couche" que Docker garde en cache pour accélérer les builds suivants.

# Image de départ : Python 3.12 officiel sur Debian "slim" (version allégée de Debian).
FROM python:3.12-slim

# Variables d'environnement définies dans l'image.
# Ne pas écrire de fichiers .pyc (inutiles dans un conteneur, ils alourdissent l'image).
ENV PYTHONDONTWRITEBYTECODE=1
# Afficher les logs immédiatement, sans mémoire tampon (sinon "docker logs" peut rester vide).
ENV PYTHONUNBUFFERED=1
# Ne pas garder le cache de pip : image plus légère.
ENV PIP_NO_CACHE_DIR=1

# Dossier de travail dans le conteneur (créé s'il n'existe pas). Les commandes suivantes s'y exécutent.
WORKDIR /app

# On copie D'ABORD uniquement requirements.txt (le "." désigne le WORKDIR, donc /app).
# Astuce de cache : tant que ce fichier ne change pas, Docker réutilise la couche suivante
# (l'installation des dépendances, qui est lente) au lieu de tout réinstaller.
COPY requirements.txt .

# Installe les dépendances de production dans l'image.
RUN pip install -r requirements.txt

# Ensuite seulement, on copie le code (qui change souvent) : après une modification du code,
# seule cette étape est refaite, pas l'installation des dépendances.
COPY app ./app

# Sécurité : on crée un utilisateur sans privilèges ("appuser")...
RUN useradd --create-home appuser
# ...et on l'utilise pour la suite : si l'API était piratée, l'attaquant ne serait pas root.
USER appuser

# Documente le port sur lequel l'API écoute. EXPOSE n'ouvre rien à lui seul :
# c'est la section "ports:" de docker-compose.yml qui publie le port sur ta machine.
EXPOSE 8000

# Commande lancée au démarrage du conteneur (forme "tableau JSON", recommandée).
# app.main:app = "dans le module app/main.py, l'objet nommé app".
# --host 0.0.0.0 : écouter sur toutes les interfaces réseau du conteneur. Avec 127.0.0.1,
# l'API ne serait joignable que depuis l'intérieur du conteneur lui-même.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
