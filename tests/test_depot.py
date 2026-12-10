"""Tests des requêtes SQL (module depot)."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

import pytest

from backend.app.db import depot
from backend.app.models.domaine import PeriodeEtat, Source, Transit
from tests.outils import MAINTENANT, date, periode


def enregistrer(connexion: sqlite3.Connection, *periodes: PeriodeEtat) -> None:
    with connexion:
        depot.enregistrer_periodes(connexion, periodes, importe_le=MAINTENANT)


def lignes_a(connexion: sqlite3.Connection, instant: str) -> list[str]:
    return [p.ligne_id for p in depot.lire_periodes_contenant(connexion, date(instant))]


def test_l_enregistrement_des_periodes_est_idempotent(connexion: sqlite3.Connection) -> None:
    enregistrer(connexion, periode("L03", "2026-12-01T08:00", "2026-12-01T17:00"))
    enregistrer(connexion, periode("L03", "2026-12-01T08:00", "2026-12-01T17:00"))
    assert depot.compter_periodes(connexion) == {"historique": 1}


def test_un_nouvel_import_met_a_jour_la_fin(connexion: sqlite3.Connection) -> None:
    enregistrer(connexion, periode("L03", "2026-12-01T08:00", None))
    enregistrer(connexion, periode("L03", "2026-12-01T08:00", "2026-12-02T08:00"))
    (lue,) = depot.lire_periodes_contenant(connexion, date("2026-12-01T12:00"))
    assert lue.fin == date("2026-12-02T08:00")


def test_lecture_des_periodes_contenant_un_instant(connexion: sqlite3.Connection) -> None:
    enregistrer(
        connexion,
        periode("L01", "2026-12-01T08:00", "2026-12-01T17:00"),
        periode("L02", "2026-12-01T12:00", None, source=Source.PREVISIONNEL),
    )
    assert lignes_a(connexion, "2026-12-01T13:00") == ["L01", "L02"]
    assert lignes_a(connexion, "2026-12-01T18:00") == ["L02"]


def test_une_ligne_inconnue_est_refusee_par_la_base(connexion: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        enregistrer(connexion, periode("L99", "2026-12-01T08:00", None))


def test_suppression_d_une_source(connexion: sqlite3.Connection) -> None:
    enregistrer(
        connexion,
        periode("L01", "2026-12-01T08:00", None),
        periode("L02", "2026-12-20T08:00", None, source=Source.PREVISIONNEL),
    )
    with connexion:
        assert depot.supprimer_periodes(connexion, Source.PREVISIONNEL) == 1
    assert depot.compter_periodes(connexion) == {"historique": 1}


def test_lecture_des_transits_dans_la_fenetre_de_validite(connexion: sqlite3.Connection) -> None:
    with connexion:
        depot.enregistrer_transits(
            connexion,
            [
                Transit(ligne_id="L01", horodatage=date("2026-12-01T10:00"), valeur_mw=40),
                Transit(ligne_id="L01", horodatage=date("2026-12-01T11:00"), valeur_mw=42),
                Transit(ligne_id="L02", horodatage=date("2026-12-01T07:00"), valeur_mw=10),
            ],
        )
    transits = depot.lire_transits_a(connexion, date("2026-12-01T11:30"), timedelta(minutes=90))
    # L01 : la mesure la plus récente ; L02 : mesure trop ancienne, ignorée.
    assert [(t.ligne_id, t.valeur_mw) for t in transits] == [("L01", 42)]


def test_journal_des_imports(connexion: sqlite3.Connection) -> None:
    with connexion:
        depot.journaliser_import(
            connexion,
            type_import="travaux",
            fichier="programme.csv",
            format_fichier="travaux_csv",
            nb_enregistrements=12,
            importe_le=MAINTENANT,
        )
    (entree,) = depot.lire_journal_imports(connexion)
    assert (entree.type_import, entree.nb_enregistrements) == ("travaux", 12)
    assert entree.importe_le == MAINTENANT
