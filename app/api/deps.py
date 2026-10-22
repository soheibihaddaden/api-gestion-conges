# Dépendances partagées : session de base, utilisateur connecté, contrôle des rôles.
# (Rappel : une dépendance est exécutée par FastAPI AVANT la route, et son résultat lui est passé.)

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Role, User

# Lit le token dans l'en-tête "Authorization: Bearer <token>" (401 automatique s'il manque).
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

# Alias réutilisables dans les signatures des routes.
SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(oauth2_scheme)]


# Renvoie l'utilisateur connecté à partir du token, ou répond 401.
def get_current_user(db: SessionDep, token: TokenDep) -> User:
    # Même erreur quelle que soit la cause : on ne donne pas d'indice à un attaquant.
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Identifiants invalides ou token expiré",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        # Vérifie signature + expiration, puis lit l'id de l'utilisateur dans "sub".
        user_id = int(decode_access_token(token)["sub"])
    # Token invalide/expiré, "sub" absent ou non numérique.
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise credentials_exception
    # SELECT par clé primaire.
    user = db.get(User, user_id)
    # Compte supprimé ou désactivé depuis l'émission du token.
    if user is None or not user.is_active:
        raise credentials_exception
    return user


# "current_user: CurrentUser" dans une route = il faut être connecté.
CurrentUser = Annotated[User, Depends(get_current_user)]


# FABRIQUE DE DÉPENDANCES : require_roles n'est pas elle-même une dépendance, c'est une fonction
# qui CONSTRUIT une dépendance. *roles accepte un nombre quelconque d'arguments, regroupés dans
# un tuple : require_roles(Role.HR) ou require_roles(Role.MANAGER, Role.HR).
def require_roles(*roles: Role):
    # Fonction définie À L'INTÉRIEUR d'une autre : elle "se souvient" de la variable roles
    # même après la fin de require_roles (on appelle ça une fermeture, ou "closure").
    def role_checker(current_user: CurrentUser) -> User:
        # "not in" : le rôle de l'utilisateur ne fait pas partie des rôles autorisés.
        if current_user.role not in roles:
            # 403 : connecté, mais pas le droit.
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Action non autorisée pour votre rôle",
            )
        return current_user

    # On renvoie la fonction elle-même (sans l'appeler) : FastAPI l'appellera à chaque requête.
    return role_checker


# Alias : "hr: CurrentHR" dans une route = il faut être connecté avec le rôle RH.
CurrentHR = Annotated[User, Depends(require_roles(Role.HR))]
