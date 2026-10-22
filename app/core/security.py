# datetime : date/heure ; timedelta : une durée ; timezone : fuseau horaire (on utilise UTC).
from datetime import datetime, timedelta, timezone

# PyJWT (le paquet s'appelle PyJWT, mais s'importe sous le nom "jwt").
# jwt.encode() fabrique un token signé ; jwt.decode() vérifie sa signature et le relit.
import jwt
# PasswordHash : outil de pwdlib pour hacher et vérifier des mots de passe.
from pwdlib import PasswordHash

from app.core.config import settings

# recommended() choisit l'algorithme conseillé actuellement : Argon2id.
# Argon2 est volontairement LENT et gourmand en mémoire : pour un attaquant qui a volé
# la base, tester des milliards de mots de passe devient extrêmement coûteux.
password_hash = PasswordHash.recommended()


# Transforme un mot de passe en clair en empreinte (hash) que l'on peut stocker en base.
def hash_password(password: str) -> str:
    # Renvoie une chaîne du type "$argon2id$v=19$m=65536,t=3,p=4$<sel>$<hash>".
    # Un "sel" aléatoire est ajouté à chaque fois : deux utilisateurs avec le même
    # mot de passe n'ont donc pas le même hash.
    return password_hash.hash(password)


# Vérifie qu'un mot de passe en clair correspond à un hash stocké.
def verify_password(plain_password: str, hashed_password: str) -> bool:
    # Le hash contient l'algorithme, les paramètres et le sel : pwdlib re-hache le mot de passe
    # fourni avec les mêmes réglages et compare les deux résultats. Renvoie True ou False.
    return password_hash.verify(plain_password, hashed_password)


# Fabrique un JWT pour un utilisateur. "subject" = qui est authentifié (ici l'id de l'utilisateur).
# "expires_delta: timedelta | None = None" : paramètre facultatif pour choisir une autre durée.
def create_access_token(subject: str | int, expires_delta: timedelta | None = None) -> str:
    # Sans durée fournie, on prend celle de la configuration (30 minutes par défaut).
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    # Date d'expiration = maintenant (en UTC, pour éviter les soucis de fuseau) + durée.
    expire = datetime.now(timezone.utc) + expires_delta
    # Le "payload" est le contenu du token, sous forme de "claims" (affirmations) standardisés :
    #   "sub" (subject)    : l'identifiant de l'utilisateur, en texte (exigé par la norme JWT) ;
    #   "exp" (expiration) : après cette date, jwt.decode() refusera le token.
    # ATTENTION : le payload est seulement encodé en base64, PAS chiffré. N'importe qui peut le lire
    # (essaie sur jwt.io) : on n'y met donc jamais de mot de passe ni de donnée sensible.
    payload = {"sub": str(subject), "exp": expire}
    # Signe le payload avec la clé secrète. Si quelqu'un modifie le token (ex. change "sub"),
    # la signature ne correspondra plus et le token sera rejeté.
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


# Vérifie un token et renvoie son payload (un dict Python).
def decode_access_token(token: str) -> dict:
    # Vérifie la signature ET la date d'expiration. En cas de problème, lève une exception
    # de la famille jwt.InvalidTokenError (ExpiredSignatureError, InvalidSignatureError...).
    # algorithms=[...] : liste des algorithmes acceptés. Elle est obligatoire : elle empêche
    # un attaquant d'envoyer un token "alg: none" (sans signature) qui serait accepté.
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
