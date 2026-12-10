"""Tests du générateur du jeu de démonstration."""

from __future__ import annotations

import sqlite3
from itertools import combinations
from pathlib import Path

from backend.app.db import depot
from backend.app.imports.service import importer_fichier
from backend.app.models.config import Configuration
from scripts.generer_demo import FICHIERS_DEMO, ecrire_jeu_demo, generer_jeu_demo
from tests.outils import date

REFERENCE = date("2026-12-10T00:00")


def test_meme_graine_meme_jeu(configuration: Configuration) -> None:
    premier = generer_jeu_demo(configuration, REFERENCE, 7)
    assert generer_jeu_demo(configuration, REFERENCE, 7) == premier


def test_le_chantier_en_cours_est_ouvert_dans_l_historique(configuration: Configuration) -> None:
    jeu = generer_jeu_demo(configuration, REFERENCE, 7)
    en_cours = [p for p in jeu.historique if p["fin"] is None]
    assert [(p["ligne_id"], p["etat"]) for p in en_cours] == [("L03", "consignee")]
    assert any(t["ligne_id"] == "L03" and t["debut"] < REFERENCE for t in jeu.travaux)


def test_pas_deux_chantiers_simultanes_sur_une_meme_ligne(configuration: Configuration) -> None:
    jeu = generer_jeu_demo(configuration, REFERENCE, 7)
    for a, b in combinations(jeu.travaux, 2):
        if a["ligne_id"] == b["ligne_id"]:
            assert a["fin"] <= b["debut"] or b["fin"] <= a["debut"]


def test_les_fichiers_generes_sont_importables(
    connexion: sqlite3.Connection, configuration: Configuration, tmp_path: Path
) -> None:
    jeu = generer_jeu_demo(configuration, REFERENCE, 7)
    chemins = ecrire_jeu_demo(jeu, configuration, tmp_path)
    assert {chemin.name for chemin in chemins.values()} == set(FICHIERS_DEMO.values())

    for type_import, chemin in chemins.items():
        importer_fichier(
            connexion,
            configuration,
            chemin.read_bytes(),
            type_import=type_import,
            nom_fichier=chemin.name,
        )
    comptes = depot.compter_periodes(connexion)
    assert comptes["historique"] > 10 and comptes["previsionnel"] > 10
    assert depot.lire_bornes_transits(connexion)[1] == date("2026-12-09T23:00")
