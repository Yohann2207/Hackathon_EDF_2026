"""Tests de la comparaison de deux instants et de la chronologie (événements, fenêtres)."""

from __future__ import annotations

import sqlite3

from backend.app.db import depot
from backend.app.models.config import Configuration
from backend.app.models.domaine import PeriodeEtat, Source
from backend.app.services.chronologie import evenements_entre, fenetres_contraintes, partie_visible
from backend.app.services.diff import diff
from tests.outils import MAINTENANT, date, periode

DEBUT_JOUR, FIN_JOUR = date("2026-12-01T00:00"), date("2026-12-02T00:00")


def enregistrer(connexion: sqlite3.Connection, *periodes: PeriodeEtat) -> None:
    with connexion:
        depot.enregistrer_periodes(connexion, periodes, importe_le=MAINTENANT)


# --- Comparaison ---------------------------------------------------------------------------


def test_diff_liste_les_lignes_modifiees_et_les_contraintes(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    prevue = periode("L02", "2026-12-15T08:00", "2026-12-15T17:00", source=Source.PREVISIONNEL)
    enregistrer(connexion, prevue)

    t1, t2 = date("2026-12-14T10:00"), date("2026-12-15T10:00")
    resultat = diff(connexion, configuration, t1, t2, MAINTENANT)

    assert [c.ligne_id for c in resultat.changements] == ["L02"]
    changement = resultat.changements[0]
    assert (changement.avant.etat, changement.apres.etat) == ("sous_tension", "consignee")
    assert changement.etat_modifie and not changement.annotation_modifiee
    assert {c.id for c in resultat.contraintes_apparues} == {"R01-1", "TOPO-ANT-P04"}
    assert resultat.contraintes_disparues == []


def test_diff_entre_deux_instants_identiques_est_vide(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    resultat = diff(connexion, configuration, MAINTENANT, MAINTENANT, MAINTENANT)
    assert resultat.changements == []
    assert resultat.contraintes_apparues == resultat.contraintes_disparues == []


# --- Partie visible d'une période ----------------------------------------------------------


def test_une_periode_historique_en_cours_s_arrete_a_maintenant() -> None:
    visible = partie_visible(periode("L01", "2026-12-09T08:00", None), MAINTENANT)
    assert visible is not None
    assert visible.fin == MAINTENANT


def test_une_periode_prevue_commence_au_plus_tot_a_maintenant() -> None:
    prevue = periode("L01", "2026-12-09T08:00", "2026-12-11T17:00", source=Source.PREVISIONNEL)
    visible = partie_visible(prevue, MAINTENANT)
    assert visible is not None
    assert (visible.debut, visible.fin) == (MAINTENANT, prevue.fin)


def test_une_periode_prevue_deja_passee_n_est_plus_visible() -> None:
    prevue = periode("L01", "2026-12-01T08:00", "2026-12-01T17:00", source=Source.PREVISIONNEL)
    assert partie_visible(prevue, MAINTENANT) is None


# --- Événements et fenêtres de contraintes -------------------------------------------------


def test_evenements_entre_ignore_l_etat_par_defaut(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    enregistrer(
        connexion,
        periode("L01", "2026-12-01T00:00", "2026-12-02T00:00", etat="sous_tension"),
        periode("L03", "2026-12-01T08:00", "2026-12-01T17:00"),
    )
    evenements = evenements_entre(connexion, configuration, DEBUT_JOUR, FIN_JOUR, MAINTENANT)
    assert [(e.ligne_id, e.etat) for e in evenements] == [("L03", "consignee")]


def test_fenetres_contraintes_sur_une_journee(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    enregistrer(connexion, periode("L13", "2026-12-01T08:00", "2026-12-01T17:00"))
    fenetres = fenetres_contraintes(connexion, configuration, DEBUT_JOUR, FIN_JOUR, MAINTENANT)
    assert [(f.contrainte.id, f.debut, f.fin) for f in fenetres] == [
        ("R05-1", date("2026-12-01T08:00"), date("2026-12-01T17:00"))
    ]


def test_une_ligne_simulee_est_signalee_comme_ajoutee(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    from backend.app.models.domaine import LigneAjoutee
    from backend.app.services.diff import comparer
    from backend.app.services.etat import etat_reseau_a
    from backend.app.services.simulation import simuler

    reelle = etat_reseau_a(connexion, configuration, MAINTENANT, MAINTENANT)
    nouvelle = LigneAjoutee(id="SIM-L1", poste_a="P04", poste_b="P11")
    simulee = simuler(connexion, configuration, MAINTENANT, MAINTENANT, lignes_ajoutees=[nouvelle])
    difference = comparer(reelle, simulee)
    assert difference.lignes_ajoutees == ["SIM-L1"]
    assert difference.changements == []
