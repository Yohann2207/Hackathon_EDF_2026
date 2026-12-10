"""Tests des exports : images du schéma (SVG, PNG, PDF) et rapport Word d'une journée."""

from __future__ import annotations

import io
import sqlite3
import zipfile

import pytest

pytest.importorskip("matplotlib")
pytest.importorskip("docx")

from backend.app.db import depot
from backend.app.models.config import Configuration
from backend.app.services.etat import etat_reseau_a
from backend.app.services.exports.rapport_comparaison import generer_rapport_comparaison
from backend.app.services.exports.rapport_docx import generer_rapport
from backend.app.services.exports.rendu import (
    dessiner_reseau,
    dessiner_schema_poste,
    figure_en_octets,
)
from backend.app.services.schema_poste import construire_schema_poste
from tests.outils import MAINTENANT, date, periode

SIGNATURES = {"png": b"\x89PNG", "pdf": b"%PDF", "svg": b"<?xml"}


@pytest.fixture
def connexion_avec_travaux(connexion: sqlite3.Connection) -> sqlite3.Connection:
    with connexion:
        depot.enregistrer_periodes(
            connexion,
            [
                periode("L02", "2026-12-01T08:00", "2026-12-01T17:00", annotation="Élagage"),
                periode("L11", "2026-12-01T09:00", "2026-12-01T12:00"),
            ],
            importe_le=MAINTENANT,
        )
    return connexion


@pytest.mark.parametrize("format_image", ["svg", "png", "pdf"])
def test_le_schema_s_exporte_dans_chaque_format(
    connexion_avec_travaux: sqlite3.Connection, configuration: Configuration, format_image: str
) -> None:
    instant = date("2026-12-01T10:00")
    etat = etat_reseau_a(connexion_avec_travaux, configuration, instant, MAINTENANT)
    figure = dessiner_reseau(configuration, etat, transits={"L01": 42.0}, titre="Essai")
    contenu = figure_en_octets(figure, format_image, dpi=60)
    assert contenu.startswith(SIGNATURES[format_image])


def test_le_svg_contient_les_noms_des_postes(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    etat = etat_reseau_a(connexion, configuration, MAINTENANT, MAINTENANT)
    svg = figure_en_octets(dessiner_reseau(configuration, etat), "svg").decode()
    assert "TRAMONTANE" in svg  # le texte reste du texte (export vectoriel modifiable)


def test_le_sous_schema_d_un_poste_s_exporte(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    etat = etat_reseau_a(connexion, configuration, MAINTENANT, MAINTENANT)
    schema = construire_schema_poste("P09", configuration, etat)
    assert figure_en_octets(dessiner_schema_poste(configuration, schema), "png", dpi=60).startswith(
        SIGNATURES["png"]
    )


def test_rapport_word_d_une_journee(
    connexion_avec_travaux: sqlite3.Connection, configuration: Configuration
) -> None:
    contenu = generer_rapport(
        connexion_avec_travaux,
        configuration,
        date("2026-12-01T00:00").date(),
        date("2026-12-01T10:00").time(),
        MAINTENANT,
    )
    with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
        texte = archive.read("word/document.xml").decode()
        images = [nom for nom in archive.namelist() if nom.startswith("word/media/")]

    assert "Rapport d'exploitation du 01/12/2026" in texte
    assert "Élagage" in texte  # tableau des travaux
    assert "TRAMONTANE (P01) est hors tension" in texte  # contraintes de la journée
    assert len(images) >= 2  # schéma du réseau + sous-schémas des postes concernés


def lire_document(contenu: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
        return archive.read("word/document.xml").decode()


def test_rapport_word_de_comparaison(
    connexion_avec_travaux: sqlite3.Connection, configuration: Configuration
) -> None:
    contenu = generer_rapport_comparaison(
        connexion_avec_travaux,
        configuration,
        date("2026-12-01T07:00"),  # avant les travaux
        date("2026-12-01T10:00"),  # pendant les travaux
        MAINTENANT,
    )
    texte = lire_document(contenu)
    assert "Comparaison de deux situations du réseau" in texte
    assert "01/12/2026 à 07:00" in texte and "01/12/2026 à 10:00" in texte
    assert "Lignes modifiées (2)" in texte
    assert "Élagage" in texte  # annotation de la ligne consignée
    assert "TRAMONTANE (P01) est hors tension" in texte  # contrainte apparue
    assert "Nouveaux risques en B" in texte


def test_rapport_de_comparaison_sans_difference(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    texte = lire_document(
        generer_rapport_comparaison(
            connexion, configuration, date("2026-12-01T07:00"), date("2026-12-01T08:00"), MAINTENANT
        )
    )
    assert "Aucune ligne ne change d'état." in texte
    assert "Aucune contrainte n'apparaît." in texte
