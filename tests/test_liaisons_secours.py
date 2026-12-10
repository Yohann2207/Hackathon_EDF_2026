"""Tests des liaisons de secours (« sous-lignes ») et de leurs conditions d'activation.

Réseau de démonstration : LEVANTE (P03) reprend 25 MW en hiver et 30 MW en été.
"""

from __future__ import annotations

import sqlite3

import pytest

from backend.app.db import depot
from backend.app.models.config import Configuration
from backend.app.models.domaine import ConsommationPoste
from backend.app.services.secours import (
    LiaisonInconnue,
    evaluer_secours,
    liaisons_secours,
    origine_secours,
    saison_de_semaine,
)
from tests.outils import date

MOIS_HIVER = [11, 12, 1, 2, 3]


@pytest.fixture
def consommations(connexion: sqlite3.Connection) -> sqlite3.Connection:
    """Trois semaines de consommation pour LEVANTE (P03)."""
    with connexion:
        depot.enregistrer_consommations(
            connexion,
            [
                ConsommationPoste(poste_id="P03", semaine=1, valeur_mw=20.0),
                ConsommationPoste(poste_id="P03", semaine=2, valeur_mw=28.0),
                ConsommationPoste(poste_id="P03", semaine=27, valeur_mw=28.0),
            ],
        )
    return connexion


@pytest.mark.parametrize(("semaine", "saison"), [(1, "hiver"), (27, "ete"), (53, "hiver")])
def test_saison_d_une_semaine(semaine: int, saison: str) -> None:
    # 2026 n'a pas de semaine 53 : repli sur la semaine 52 (décembre).
    assert saison_de_semaine(semaine, 2026, MOIS_HIVER) == saison


def test_activation_semaine_par_semaine(
    consommations: sqlite3.Connection, configuration: Configuration
) -> None:
    liaisons = {s.poste_id: s for s in liaisons_secours(consommations, configuration, 2026)}
    levante = liaisons["P03"]
    assert levante.id == "SEC-P03"
    assert levante.reprise_mw == {"hiver": 25, "ete": 30}
    resume = [(s.semaine, s.saison, s.statut, s.deficit_mw, s.activable) for s in levante.semaines]
    assert resume == [
        (1, "hiver", "couvert", 0.0, True),
        (2, "hiver", "partiel", 3.0, False),  # 28 MW à reprendre, 25 MW possibles
        (27, "ete", "couvert", 0.0, True),  # même consommation, mais 30 MW l'été
    ]
    assert levante.semaines_activables == 2
    # Un poste sans reprise ni consommation (une centrale) n'a pas de liaison de secours.
    assert "P02" not in liaisons


def test_evaluation_a_un_instant(
    consommations: sqlite3.Connection, configuration: Configuration
) -> None:
    evaluation = evaluer_secours(
        consommations, configuration, "P03", date("2026-01-07T10:00"), hors_tension={"P03"}
    )
    assert (evaluation.semaine.semaine, evaluation.semaine.activable) == (2, False)
    assert evaluation.secours_necessaire and evaluation.alimente is False


def test_un_poste_inconnu_est_refuse(
    consommations: sqlite3.Connection, configuration: Configuration
) -> None:
    with pytest.raises(LiaisonInconnue):
        evaluer_secours(consommations, configuration, "P99", date("2026-01-07T10:00"))


# --- Origine du secours -----------------------------------------------------------------------


def test_un_poste_a_voisin_unique_est_secouru_par_ce_voisin(configuration: Configuration) -> None:
    # TRAMONTANE (P01) n'est reliée qu'à GREGALE (P02).
    origine = origine_secours(configuration.reseau.postes_par_id["P01"], configuration.reseau)
    assert (origine.postes, origine.origine) == (["P02"], "deduite")


def test_plusieurs_voisins_laissent_l_origine_a_confirmer(configuration: Configuration) -> None:
    # LEVANTE (P03) : BORA (P09) est le plus proche sur le schéma, puis GREGALE, puis SIROCCO.
    origine = origine_secours(configuration.reseau.postes_par_id["P03"], configuration.reseau)
    assert (origine.postes, origine.origine) == ([], "a_confirmer")
    assert origine.candidats == ["P09", "P02", "P04"]


def test_une_origine_renseignee_fait_foi(configuration: Configuration) -> None:
    poste = configuration.reseau.postes_par_id["P03"].model_copy(update={"secours_depuis": ["P04"]})
    origine = origine_secours(poste, configuration.reseau)
    assert (origine.postes, origine.origine, origine.candidats) == (["P04"], "renseignee", [])


def test_le_secours_exige_un_poste_de_secours_alimente(
    consommations: sqlite3.Connection, configuration: Configuration
) -> None:
    instant = date("2026-01-07T10:00")
    coupe_avec_voisin = evaluer_secours(
        consommations, configuration, "P01", instant, hors_tension={"P01", "P02"}
    )
    assert coupe_avec_voisin.postes_secours == ["P02"]
    assert coupe_avec_voisin.postes_secours_alimentes is False
    seul = evaluer_secours(consommations, configuration, "P01", instant, hors_tension={"P01"})
    assert seul.postes_secours_alimentes is True
