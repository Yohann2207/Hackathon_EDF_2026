"""Tests de l'analyse du secours (consommation comparée à la capacité de reprise)."""

from __future__ import annotations

import sqlite3

import pytest

from backend.app.db import depot
from backend.app.models.config import Configuration, Poste
from backend.app.models.domaine import ConsommationPoste
from backend.app.services.etat import etat_reseau_a
from backend.app.services.secours import bilan_secours, saison_de, semaine_de
from tests.outils import MAINTENANT, date, periode


def poste(**reprise: float) -> Poste:
    return Poste(id="P", nom="P", type="poste_source", tension_kv=90, x=0, y=0, reprise_mw=reprise)


@pytest.mark.parametrize(
    ("consommation", "reprise", "statut", "deficit"),
    [
        (12.0, {"hiver": 15.0}, "couvert", 0.0),
        (20.0, {"hiver": 15.0}, "partiel", 5.0),
        (20.0, {"hiver": 0.0}, "aucun", 20.0),
        (None, {"hiver": 15.0}, "inconnu", None),
        (20.0, {"ete": 15.0}, "inconnu", None),  # pas de valeur pour l'hiver
    ],
)
def test_bilan_de_secours(
    consommation: float | None, reprise: dict[str, float], statut: str, deficit: float | None
) -> None:
    bilan = bilan_secours(poste(**reprise), consommation, "hiver")
    assert (bilan.statut, bilan.deficit_mw) == (statut, deficit)


def test_semaine_et_saison() -> None:
    assert semaine_de(date("2026-12-10T12:00")) == 50
    assert saison_de(date("2026-12-10T12:00"), [11, 12, 1, 2, 3]) == "hiver"
    assert saison_de(date("2026-07-14T12:00"), [11, 12, 1, 2, 3]) == "ete"


def test_un_poste_coupe_dont_le_secours_est_insuffisant(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    # TRAMONTANE (P01) : reprise d'hiver de 6 MW dans reseau.yaml, 14 MW consommés.
    with connexion:
        travaux = periode("L11", "2026-11-20T08:00", "2026-11-20T16:00")
        depot.enregistrer_periodes(connexion, [travaux], importe_le=MAINTENANT)
        depot.enregistrer_consommations(
            connexion, [ConsommationPoste(poste_id="P01", semaine=47, valeur_mw=14.0)]
        )

    etat = etat_reseau_a(connexion, configuration, date("2026-11-20T10:00"), MAINTENANT)

    (bilan,) = etat.secours
    assert (bilan.poste_id, bilan.statut, bilan.deficit_mw) == ("P01", "partiel", 8.0)
    secours = next(c for c in etat.contraintes if c.id == "SEC-P01")
    assert secours.gravite == "critique"
    assert "déficit de 8.0 MW" in secours.message


def test_les_risques_n1_portent_le_bilan_des_postes_menaces(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    with connexion:
        depot.enregistrer_consommations(
            connexion, [ConsommationPoste(poste_id="P12", semaine=50, valeur_mw=11.5)]
        )
    etat = etat_reseau_a(connexion, configuration, date("2026-12-10T10:00"), MAINTENANT)

    l14 = next(r for r in etat.risques_n1 if r.ligne_id == "L14")
    assert [(b.poste_id, b.deficit_mw) for b in l14.bilans] == [("P12", 1.5)]
    assert l14.deficit_total_mw == 1.5
    l11 = next(r for r in etat.risques_n1 if r.ligne_id == "L11")
    assert l11.bilans[0].statut == "inconnu"  # pas de consommation pour TRAMONTANE
    assert l11.deficit_total_mw is None
