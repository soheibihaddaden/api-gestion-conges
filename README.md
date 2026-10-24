# API de demandes de congés

API REST de gestion des congés : employés, demandes, validation par le manager et solde de jours. Elle est construite avec **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.0**, une authentification **JWT**, **Docker** et des tests **PyTest**.

C'est un projet d'apprentissage : **chaque ligne de code est commentée en français**. C'est la suite du projet [API de gestion de stock](https://github.com/soheibihaddaden/api-gestion-stock). Les notions déjà vues là-bas sont rappelées brièvement, les nouvelles sont expliquées en détail (voir [Nouveaux concepts](#nouveaux-concepts-par-rapport-au-projet-stock)).

## Fonctionnalités

- **3 rôles** : employé, manager, RH
- Les **RH** créent les comptes, choisissent le rôle et le manager de chacun, et ajustent les soldes
- Un employé **pose une demande** : les jours ouvrés (lundi → vendredi) sont calculés automatiquement
- Contrôles à la création : pas de date passée, pas de période sans jour ouvré, pas de chevauchement avec une autre demande, solde suffisant (en tenant compte des demandes encore en attente)
- **Validation ou refus** par le manager de l'employé, ou par les RH, avec un commentaire facultatif. Personne ne valide sa propre demande.
- À la validation, les jours sont **décomptés du solde**. Annuler un congé validé et pas encore commencé **rend les jours**.
- **Visibilité selon le rôle** : un employé voit ses demandes, un manager celles de son équipe, les RH toutes les demandes

### Cycle de vie d'une demande

```
pending ──approve (manager / RH)──► approved ──cancel (employé, avant le début : jours rendus)──► cancelled
   │
   ├──reject (manager / RH)──► rejected
   │
   └──cancel (employé)──► cancelled
```

## Architecture

```
.
├── app/
│   ├── main.py                    # Point d'entrée : app FastAPI + routeurs
│   ├── core/config.py             # Configuration (.env)
│   ├── core/security.py           # Argon2 + JWT
│   ├── db/                        # Base, engine/session, init_db (tables + 1er compte RH)
│   ├── models/
│   │   ├── user.py                # User + enum Role + auto-référence manager/équipe
│   │   └── leave_request.py       # LeaveRequest + enum LeaveStatus
│   ├── schemas/                   # Schémas Pydantic (user, leave_request, token)
│   ├── services/
│   │   └── leave_rules.py         # Règles métier : jours ouvrés, chevauchement, droits
│   └── api/
│       ├── deps.py                # Utilisateur connecté + fabrique require_roles(...)
│       └── routes/                # auth.py, users.py, leave_requests.py
├── tests/                         # PyTest sur PostgreSQL
├── Dockerfile
└── docker-compose.yml             # API (port 8001) + PostgreSQL (port 5434)
```

## Nouveaux concepts par rapport au projet stock

| Concept | Où le voir |
|---|---|
| **Enum de rôles** stockée dans un type ENUM PostgreSQL | `app/models/user.py` |
| **Auto-référence** : un utilisateur pointe vers un autre utilisateur (son manager), `remote_side` | `app/models/user.py` |
| **Deux clés étrangères vers la même table** : `relationship(foreign_keys=...)` | `app/models/leave_request.py` |
| **Plusieurs contraintes CHECK** au niveau de la table | `app/models/leave_request.py` |
| **`model_validator`** : valider deux champs ensemble (fin ≥ début) | `app/schemas/leave_request.py` |
| **Fabrique de dépendances** `require_roles(...)` et **closure** | `app/api/deps.py` |
| **Couche service** : la logique métier séparée des routes | `app/services/leave_rules.py` |
| Requête de **chevauchement de périodes** et **agrégat `SUM` + `COALESCE`** | `app/services/leave_rules.py` |
| **Filtrer une liste selon le rôle**, avec un **JOIN** | `list_leave_requests` dans `leave_requests.py` |
| **`Query(alias="status")`** : nom d'URL différent du nom Python | `leave_requests.py` |
| **Corps de requête facultatif** (`ReviewDecision \| None = None`) | `approve_leave_request` |
| **`db.get(..., with_for_update=True)`** : verrouiller deux lignes dans une transaction | `approve_leave_request` |
| **Actions en POST** (`/approve`, `/reject`, `/cancel`) plutôt qu'un PATCH du statut | `leave_requests.py` |
| **`pytest.mark.parametrize`** : un test, plusieurs jeux de données | `tests/test_leave_rules.py` |
| **Fixture « factory »** qui renvoie une fonction (`make_user`) | `tests/conftest.py` |
| **Tests unitaires** (fonction pure) vs **tests d'intégration** (HTTP + base) | `tests/` |

## Parcours d'apprentissage

1. `app/models/user.py` puis `app/models/leave_request.py` : les tables et leurs relations
2. `app/schemas/` : formats d'entrée et de sortie, `model_validator`
3. `app/services/leave_rules.py` : les règles métier, sans HTTP
4. `app/api/deps.py` : `require_roles`
5. `app/api/routes/users.py` puis `leave_requests.py` : les routes
6. `tests/test_leave_rules.py` (unitaires), puis les autres fichiers de tests

## Démarrer avec Docker

```bash
cp .env.example .env          # configuration (change SECRET_KEY en vrai projet)
docker compose up --build     # API + PostgreSQL
```

- API : http://localhost:8001
- Swagger : http://localhost:8001/docs
- Compte RH créé au démarrage : `rh@example.com` / `rh12345678`

Les ports (8001 pour l'API, 5434 pour PostgreSQL) sont différents de ceux du projet stock : les deux peuvent tourner en même temps.

## Développement local

```bash
python3 -m venv .venv && source .venv/bin/activate   # fish : source .venv/bin/activate.fish
pip install -r requirements-dev.txt
cp .env.example .env
docker compose up -d db                               # seulement PostgreSQL
uvicorn app.main:app --reload --port 8001
```

## Tests

```bash
docker compose up -d db   # PostgreSQL doit tourner
pytest                    # 33 tests
```

Les tests utilisent une base séparée `conges_db_test`, créée automatiquement. Chaque test s'exécute dans une transaction annulée à la fin.

## Endpoints

| Méthode | Chemin | Accès | Description |
|---|---|---|---|
| POST | `/auth/login` | public | Obtenir un JWT (`username` = e-mail) |
| GET | `/auth/me` | connecté | Mon profil et mon solde |
| POST | `/users` | RH | Créer un compte (rôle, manager, solde) |
| GET | `/users` | RH | Lister les comptes (`role`, `skip`, `limit`) |
| GET | `/users/{id}` | RH | Détail d'un compte |
| PATCH | `/users/{id}` | RH | Modifier rôle, manager, solde, activation |
| POST | `/leave-requests` | connecté | Poser une demande pour moi |
| GET | `/leave-requests` | connecté | Demandes visibles selon mon rôle (`status`, `skip`, `limit`) |
| GET | `/leave-requests/{id}` | demandeur, son manager, RH | Détail d'une demande |
| POST | `/leave-requests/{id}/approve` | manager de l'employé, RH | Valider (décompte le solde) |
| POST | `/leave-requests/{id}/reject` | manager de l'employé, RH | Refuser |
| POST | `/leave-requests/{id}/cancel` | demandeur | Annuler (rend les jours si déjà validée) |
| GET | `/health` | public | Vérifier que l'API répond |

## Scénario à essayer dans Swagger

1. **Authorize** avec `rh@example.com` / `rh12345678`
2. `POST /users` : crée une manager `{"email": "manon@example.com", "password": "password123", "full_name": "Manon", "role": "manager"}`
3. `POST /users` : crée un employé avec `"manager_id"` = l'id de Manon
4. **Authorize** avec le compte de l'employé, puis `POST /leave-requests` sur une semaine à venir
5. **Authorize** avec Manon, puis `POST /leave-requests/{id}/approve`
6. Reconnecte-toi en employé : `GET /auth/me` montre le solde diminué

## Pour aller plus loin

- Déduire les **jours fériés** du calcul des jours ouvrés
- **Demi-journées** de congé (solde en `Numeric` au lieu d'un entier)
- **Types de congés** (payés, sans solde, maladie) avec des règles différentes
- **Notifications** par e-mail au manager (tâches en arrière-plan avec `BackgroundTasks`)
- **Migrations Alembic**
