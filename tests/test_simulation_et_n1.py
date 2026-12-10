"""Tests de l'analyse N-1 (lignes critiques) et de la simulation de consignations."""

from __future__ import annotations

import sqlite3

import pytest

from backend.app.db import depot
from backend.app.models.config import Configuration
from backend.app.models.domaine import Source
from backend.app.services.analyse_n1 import analyser_n1
from backend.app.services.simulation import ErreurSimulation, appliquer_scenario, simuler
from backend.app.services.topologie import lignes_critiques
from tests.outils import MAINTENANT, date, etats_lignes, periode
from tests.test_topologie import aretes


def critiques(configuration: Configuration, **etats: str) -> dict[str, set[str]]:
    lignes = {e.ligne_id: e for e in etats_lignes(configuration, **etats)}
    analyse = analyser_n1(lignes, configuration.reseau)
    return {ligne: set(postes) for ligne, postes in analyse.lignes_critiques.items()}


# --- Lignes critiques -------------------------------------------------------------------


def test_lignes_critiques_d_une_antenne() -> None:
    # S - A - B : perdre S-A coupe A et B ; perdre A-B coupe B.
    assert lignes_critiques("SAB", aretes("SA", "AB"), ["S"]) == {"L1": {"A", "B"}, "L2": {"B"}}


def test_une_boucle_n_a_pas_de_ligne_critique() -> None:
    assert lignes_critiques("SAB", aretes("SA", "AB", "BS"), ["S"]) == {}


def test_en_temps_normal_seules_les_antennes_sont_critiques(configuration: Configuration) -> None:
    # TRAMONTANE (L11) et SOLANO (L14) n'ont qu'une ligne ; MARIN et MELTEM sont des sources.
    assert critiques(configuration) == {"L11": {"P01"}, "L14": {"P12"}}


def test_une_consignation_rend_la_ligne_restante_critique(configuration: Configuration) -> None:
    assert critiques(configuration, L03="consignee")["L02"] == {"P04"}


# --- Scénarios ----------------------------------------------------------------------------


def test_un_scenario_avec_ligne_inconnue_est_refuse(configuration: Configuration) -> None:
    with pytest.raises(ErreurSimulation, match="Lignes inconnues : L99"):
        appliquer_scenario(etats_lignes(configuration), configuration, hors_service=["L99"])


def test_un_scenario_contradictoire_est_refuse(configuration: Configuration) -> None:
    with pytest.raises(ErreurSimulation, match="à la fois"):
        appliquer_scenario(
            etats_lignes(configuration), configuration, hors_service=["L01"], en_service=["L01"]
        )


def test_simuler_la_perte_d_un_second_ouvrage(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    with connexion:
        travaux = periode("L03", "2026-12-01T08:00", "2026-12-01T17:00")
        depot.enregistrer_periodes(connexion, [travaux], importe_le=MAINTENANT)
    instant = date("2026-12-01T10:00")

    etat = simuler(connexion, configuration, instant, MAINTENANT, hors_service=["L02"])

    assert etat.simulation
    l02 = next(e for e in etat.lignes if e.ligne_id == "L02")
    assert (l02.etat, l02.en_service, l02.source) == ("consignee", False, Source.SIMULATION)
    assert "TOPO-HT-P04" in {c.id for c in etat.contraintes}
    assert depot.compter_periodes(connexion) == {"historique": 1}  # rien n'est enregistré


def test_simuler_l_annulation_d_un_chantier(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    with connexion:
        travaux = periode("L03", "2026-12-01T08:00", "2026-12-01T17:00")
        depot.enregistrer_periodes(connexion, [travaux], importe_le=MAINTENANT)

    instant = date("2026-12-01T10:00")
    etat = simuler(connexion, configuration, instant, MAINTENANT, en_service=["L03"])

    assert all(e.en_service for e in etat.lignes)
    assert etat.contraintes == []


def test_l_etat_reel_porte_les_risques_n1(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    etat = simuler(connexion, configuration, MAINTENANT, MAINTENANT)
    assert not etat.simulation
    assert [(r.ligne_id, r.postes_coupes) for r in etat.risques_n1] == [
        ("L11", ["P01"]),
        ("L14", ["P12"]),
    ]
