"""Tests des imports de fichiers (lecture, contrôles, enregistrement)."""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest

from backend.app.db import depot
from backend.app.imports import ErreurImport
from backend.app.imports.conversion import lire_nombre, traduire_etat
from backend.app.imports.service import importer_fichier
from backend.app.models.config import Configuration
from backend.app.models.domaine import RapportImport
from tests.outils import MAINTENANT, date

EN_TETE_TRAVAUX = "reference;ouvrage;date_debut;date_fin;regime;libelle\n"


def travaux(*lignes: str) -> bytes:
    """Contenu d'un export du programme de travaux (format travaux_csv)."""
    return (EN_TETE_TRAVAUX + "\n".join(lignes) + "\n").encode("utf-8")


def importer(
    connexion: sqlite3.Connection, configuration: Configuration, contenu: bytes, **options: Any
) -> RapportImport:
    options.setdefault("type_import", "travaux")
    return importer_fichier(
        connexion, configuration, contenu, nom_fichier="test.csv", horodatage=MAINTENANT, **options
    )


def test_import_d_un_programme_de_travaux(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    contenu = travaux(
        "TRV-1;L03;12/12/2026 08:00;12/12/2026 17:00;CONSIGNATION;Remplacement d'isolateurs",
        "TRV-2;L09;13/12/2026 06:00;;regime_special;Essais",
    )
    rapport = importer(connexion, configuration, contenu)

    assert (rapport.nb_lignes_lues, rapport.nb_enregistrements) == (2, 2)
    assert rapport.remplacement
    (l03,) = depot.lire_periodes_contenant(connexion, date("2026-12-12T10:00"))
    assert (l03.etat, l03.reference, l03.annotation) == (
        "consignee",
        "TRV-1",
        "Remplacement d'isolateurs",
    )
    assert depot.lire_journal_imports(connexion)[0].type_import == "travaux"


def test_un_nouveau_programme_remplace_le_precedent(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    premier = travaux("A;L03;12/12/2026 08:00;12/12/2026 17:00;CONSIGNATION;x")
    second = travaux("B;L05;14/12/2026 08:00;14/12/2026 17:00;CONSIGNATION;y")
    importer(connexion, configuration, premier)
    importer(connexion, configuration, second)
    assert depot.compter_periodes(connexion) == {"previsionnel": 1}


def test_l_historique_est_complete_et_non_remplace(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    en_tete = "ligne;debut;fin;etat;commentaire\n"
    lignes = (
        "L01;2026-11-01 08:00;2026-11-01 17:00;CONSIGNEE;a",
        "L02;2026-11-02 08:00;;SPECIAL;b",
    )
    for ligne in lignes:
        rapport = importer(
            connexion, configuration, (en_tete + ligne).encode(), type_import="historique"
        )
        assert not rapport.remplacement
    assert depot.compter_periodes(connexion) == {"historique": 2}


def test_un_fichier_avec_erreurs_est_refuse_en_entier(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    contenu = travaux(
        "OK;L03;12/12/2026 08:00;12/12/2026 17:00;CONSIGNATION;valide",
        "E1;L99;12/12/2026 08:00;12/12/2026 17:00;CONSIGNATION;ligne inconnue",
        "E2;L03;2026-12-12;12/12/2026 17:00;CONSIGNATION;date mal formée",
        "E3;L03;13/12/2026 08:00;13/12/2026 17:00;DEMOLITION;état inconnu",
        "E4;L03;14/12/2026 17:00;14/12/2026 08:00;CONSIGNATION;fin avant début",
    )
    with pytest.raises(ErreurImport) as erreur:
        importer(connexion, configuration, contenu)

    assert erreur.value.message == "4 erreur(s) : rien n'a été importé."
    assert [d.split(" : ")[0] for d in erreur.value.details] == [
        "ligne 3",
        "ligne 4",
        "ligne 5",
        "ligne 6",
    ]
    assert "ligne inconnue 'L99'" in erreur.value.details[0]
    assert depot.compter_periodes(connexion) == {}


def test_une_colonne_manquante_est_signalee(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    contenu = b"reference,ouvrage,date_debut,date_fin,regime,libelle\n"  # mauvais séparateur
    with pytest.raises(ErreurImport, match="Colonnes absentes"):
        importer(connexion, configuration, contenu)


def test_un_mauvais_encodage_est_signale(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    ligne = "A;L03;12/12/2026 08:00;;CONSIGNATION;Élagage"
    contenu = EN_TETE_TRAVAUX.encode() + ligne.encode("cp1252")
    with pytest.raises(ErreurImport, match="encodé"):
        importer(connexion, configuration, contenu)


def test_les_chevauchements_sont_signales_sans_bloquer(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    contenu = travaux(
        "A;L03;12/12/2026 08:00;14/12/2026 17:00;CONSIGNATION;long",
        "B;L03;13/12/2026 08:00;13/12/2026 17:00;REGIME_SPECIAL;court",
    )
    rapport = importer(connexion, configuration, contenu)
    assert rapport.nb_enregistrements == 2
    assert len(rapport.avertissements) == 1
    assert "chevauche" in rapport.avertissements[0]


def test_import_de_transits(connexion: sqlite3.Connection, configuration: Configuration) -> None:
    contenu = b"ligne;horodatage;transit_mw\nL01;2026-12-01 10:00;42.5\nL02;2026-12-01 10:00;-12\n"
    rapport = importer(connexion, configuration, contenu, type_import="transits")
    assert rapport.nb_enregistrements == 2


def test_un_format_d_une_autre_nature_est_refuse(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    with pytest.raises(ErreurImport, match="ne convient pas"):
        importer(connexion, configuration, b"", nom_format="transits_csv")


def test_traduction_des_etats_insensible_a_la_casse(configuration: Configuration) -> None:
    format_travaux = configuration.imports.formats["travaux_csv"]
    assert traduire_etat("consignation", format_travaux, configuration.etats) == "consignee"
    assert traduire_etat("special", format_travaux, configuration.etats) == "special"
    with pytest.raises(ValueError, match="état inconnu"):
        traduire_etat("ouvert", format_travaux, configuration.etats)


def test_lecture_des_nombres_avec_virgule() -> None:
    assert lire_nombre("12,5", ",") == 12.5
    with pytest.raises(ValueError, match="nombre invalide"):
        lire_nombre("douze", ".")
