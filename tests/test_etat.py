"""Tests du service « état du réseau à l'instant t »."""

from __future__ import annotations

import sqlite3

from backend.app.db import depot
from backend.app.models.config import Configuration
from backend.app.models.domaine import EtatLigne, PeriodeEtat, Source
from backend.app.services.etat import etat_a, etat_reseau_a, source_pour
from tests.outils import MAINTENANT, date, periode


def etats_a(configuration: Configuration, instant: str, *periodes: PeriodeEtat) -> list[EtatLigne]:
    """États de toutes les lignes, calculés par la fonction pure ``etat_a``."""
    return etat_a(
        date(instant),
        lignes=configuration.reseau.lignes,
        periodes=periodes,
        etats=configuration.etats,
        maintenant=MAINTENANT,
    )


def etat_de(
    configuration: Configuration, ligne_id: str, instant: str, *periodes: PeriodeEtat
) -> str:
    """État d'une seule ligne."""
    etats = etats_a(configuration, instant, *periodes)
    return next(e for e in etats if e.ligne_id == ligne_id).etat


def test_la_source_depend_de_maintenant() -> None:
    assert source_pour(MAINTENANT, MAINTENANT) == Source.HISTORIQUE
    assert source_pour(date("2026-12-10T12:00:01"), MAINTENANT) == Source.PREVISIONNEL


def test_sans_periode_les_lignes_sont_dans_l_etat_par_defaut(configuration: Configuration) -> None:
    etats = etats_a(configuration, "2026-12-10T12:00")
    assert len(etats) == 16
    assert {e.etat for e in etats} == {"sous_tension"}
    assert {e.source for e in etats} == {Source.DEFAUT}


def test_une_periode_historique_s_applique_dans_le_passe(configuration: Configuration) -> None:
    travaux = periode("L03", "2026-12-01T08:00", "2026-12-01T17:00")
    assert etat_de(configuration, "L03", "2026-12-01T10:00", travaux) == "consignee"
    assert etat_de(configuration, "L03", "2026-12-01T18:00", travaux) == "sous_tension"


def test_le_debut_est_inclus_et_la_fin_exclue(configuration: Configuration) -> None:
    travaux = periode("L03", "2026-12-01T08:00", "2026-12-01T17:00")
    assert etat_de(configuration, "L03", "2026-12-01T08:00", travaux) == "consignee"
    assert etat_de(configuration, "L03", "2026-12-01T17:00", travaux) == "sous_tension"


def test_le_previsionnel_s_applique_dans_le_futur(configuration: Configuration) -> None:
    prevus = periode("L05", "2026-12-15T08:00", "2026-12-15T17:00", source=Source.PREVISIONNEL)
    assert etat_de(configuration, "L05", "2026-12-15T09:00", prevus) == "consignee"


def test_un_travail_prevu_non_realise_n_apparait_pas_dans_le_passe(
    configuration: Configuration,
) -> None:
    prevu = periode("L05", "2026-12-01T08:00", "2026-12-01T17:00", source=Source.PREVISIONNEL)
    assert etat_de(configuration, "L05", "2026-12-01T09:00", prevu) == "sous_tension"


def test_l_historique_en_cours_ne_se_prolonge_pas_dans_le_futur(
    configuration: Configuration,
) -> None:
    en_cours = periode("L05", "2026-12-09T08:00", None)
    assert etat_de(configuration, "L05", "2026-12-10T11:00", en_cours) == "consignee"
    assert etat_de(configuration, "L05", "2026-12-11T09:00", en_cours) == "sous_tension"


def test_la_periode_la_plus_recente_l_emporte(configuration: Configuration) -> None:
    periodes = (
        periode("L09", "2026-12-01T00:00", "2026-12-05T00:00", etat="special"),
        periode("L09", "2026-12-02T08:00", "2026-12-02T17:00", etat="consignee"),
    )
    assert etat_de(configuration, "L09", "2026-12-02T10:00", *periodes) == "consignee"
    assert etat_de(configuration, "L09", "2026-12-03T10:00", *periodes) == "special"


def test_l_etat_retenu_garde_les_details_de_la_periode(configuration: Configuration) -> None:
    travaux = periode("L03", "2026-12-01T08:00", "2026-12-01T17:00", annotation="Élagage")
    etats = etats_a(configuration, "2026-12-01T09:00", travaux)
    l03 = next(e for e in etats if e.ligne_id == "L03")
    assert l03.annotation == "Élagage"
    assert l03.debut == date("2026-12-01T08:00")
    assert not l03.en_service


def test_etat_reseau_a_lit_la_base_et_calcule_les_contraintes(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    with connexion:
        travaux = periode("L02", "2026-12-01T08:00", "2026-12-01T17:00")
        depot.enregistrer_periodes(connexion, [travaux], importe_le=MAINTENANT)

    etat = etat_reseau_a(connexion, configuration, date("2026-12-01T10:00"), MAINTENANT)

    assert etat.temporalite == Source.HISTORIQUE
    assert next(e for e in etat.lignes if e.ligne_id == "L02").etat == "consignee"
    assert {c.id for c in etat.contraintes} == {"R01-1", "TOPO-ANT-P04"}
