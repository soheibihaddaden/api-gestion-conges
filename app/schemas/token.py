from pydantic import BaseModel


# Réponse de POST /auth/login, au format de la norme OAuth2 (attendu aussi par Swagger).
class Token(BaseModel):
    # Le JWT à renvoyer ensuite dans l'en-tête "Authorization: Bearer <token>".
    access_token: str
    # Type de token défini par la norme.
    token_type: str = "bearer"
