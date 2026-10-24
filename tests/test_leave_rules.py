# TESTS UNITAIRES de la règle "jours ouvrés" : on teste une fonction pure, sans base ni HTTP.
# Ils sont très rapides et ne demandent aucune préparation (pas de fixture).

from datetime import date

import pytest

from app.services.leave_rules import count_business_days


# parametrize : le même test est exécuté une fois par ligne de données.
# Premier argument : les noms des paramètres ; second : la liste des cas (un tuple par cas).
# Rappel : le 19/10/2026 est un lundi.
@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        # Du lundi au vendredi : 5 jours ouvrés.
        (date(2026, 10, 19), date(2026, 10, 23), 5),
        # Un seul jour (un mardi).
        (date(2026, 10, 20), date(2026, 10, 20), 1),
        # Samedi + dimanche : 0 jour ouvré.
        (date(2026, 10, 24), date(2026, 10, 25), 0),
        # Du vendredi au lundi suivant : vendredi + lundi = 2 (le week-end ne compte pas).
        (date(2026, 10, 23), date(2026, 10, 26), 2),
        # Deux semaines complètes, du lundi au dimanche : 10.
        (date(2026, 10, 19), date(2026, 11, 1), 10),
    ],
)
def test_count_business_days(start: date, end: date, expected: int):
    assert count_business_days(start, end) == expected
