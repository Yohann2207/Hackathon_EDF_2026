"""Tests du lecteur xlsx et de l'import du classeur de référence EDF.

Le classeur de test est FICTIF : il reproduit seulement le format du classeur
EDF (mêmes feuilles, mêmes colonnes, mêmes conventions), avec trois postes A, B, C.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from backend.app.config_loader import charger_configuration
from backend.app.db import depot
from backend.app.db.connexion import connexion_base
from backend.app.imports import ErreurImport
from backend.app.imports.reference_edf import construire_reseau, deviner_sources, lire_reference
from backend.app.imports.xlsx import Classeur, date_excel
from backend.app.models.config import ConfigReseau, Configuration
from backend.app.models.domaine import Source
from backend.app.services.etat import etat_reseau_a
from backend.app.services.geometrie import tracer_lignes
from scripts.importer_reference_edf import main as importer_reference
from tests.outils_xlsx import creer_classeur, serie_excel

H = timedelta(hours=1)
DEBUT_2025 = datetime(2025, 1, 1)
DEBUT_2027 = datetime(2027, 1, 1)
LIGNES = ["A-B", "B-C_A", "B-C_B", "C-X"]


def table_horaire(debut: datetime, heures: int, indisponibles: dict[str, range]) -> list[list]:
    """Table « large » : 1 partout, 0 aux heures indiquées pour chaque ligne."""
    lignes: list[list] = [["timestamp", *LIGNES]]
    for heure in range(heures):
        lignes.append(
            [debut + heure * H]
            + [0 if heure in indisponibles.get(ligne, range(0)) else 1 for ligne in LIGNES]
        )
    return lignes


def classeur_fictif(**remplacements: list[list]) -> bytes:
    feuilles: dict[str, list[list]] = {
        "postes": [
            ["name", "Latitude", "Longitude"],
            ["A", 42.70, 9.40],
            ["B", 42.30, 9.10],
            ["C", 41.90, 8.80],
        ],
        "lignes": [["name"], *[[ligne] for ligne in LIGNES]],
        "lignes_dispo_histo": table_horaire(DEBUT_2025, 6, {"A-B": range(1, 3)}),
        "lignes_dispo_prev": table_horaire(DEBUT_2027, 12, {"B-C_A": range(8, 11)}),
        "evenements_prev": [
            ["name", "outage_begin", "outage_end", "duration_h"],
            ["B-C_A", DEBUT_2027 + 8 * H, DEBUT_2027 + 10 * H, 3],
        ],
        "lignes_puissance_histo": [
            ["timestamp", *LIGNES],
            [DEBUT_2025, 10.5, 20.25, 19.75, 3.0],
            [DEBUT_2025 + H, 11.0, 21.0, None, 3.1],
        ],
        "contraintes_texte": [
            ["line", "constraint number", "texte"],
            ["A-B", 1, "Texte fictif n°1"],
            ["A-B", 2, "Texte fictif n°2"],
        ],
        "contrainte_postes_antenne": [
            ["Pointe Soir Q80"],
            ["Preprise poste N-2 limite hiver", 10, 5],
            ["Preprise poste N-2 limite été", 8, None],
            [None, "B", "C"],
            [1, 12.5, 3],
            [2, 13, 3.5],
        ],
    }
    feuilles.update(remplacements)
    return creer_classeur(feuilles)


def lire(configuration: Configuration, contenu: bytes, **options):
    return lire_reference(contenu, configuration.imports.reference_edf, **options)


# --- Lecteur xlsx ---------------------------------------------------------------------------


def test_le_lecteur_xlsx_restitue_textes_nombres_et_cases_vides() -> None:
    classeur = Classeur(creer_classeur({"f": [["a", None, 2.5], [None, "b"]]}))
    assert classeur.noms_feuilles == ["f"]
    assert classeur.table("f") == [["a", None, 2.5], [None, "b"]]


def test_une_feuille_absente_ou_un_fichier_invalide_sont_signales() -> None:
    with pytest.raises(ErreurImport, match="absente"):
        Classeur(creer_classeur({"f": []})).table("autre")
    with pytest.raises(ErreurImport, match="pas un classeur"):
        Classeur(b"ceci n'est pas un zip")


def test_les_dates_excel_sont_arrondies_a_la_seconde() -> None:
    assert date_excel(45658.041666666657) == datetime(2025, 1, 1, 1, 0)
    assert date_excel(serie_excel(DEBUT_2027 + 8 * H)) == DEBUT_2027 + 8 * H


# --- Conversion du classeur -------------------------------------------------------------------


def test_lecture_complete_du_classeur(configuration: Configuration) -> None:
    donnees = lire(configuration, classeur_fictif())

    assert [p.nom for p in donnees.postes] == ["A", "B", "C", "X"]
    assert [(ligne.nom, ligne.poste_a, ligne.poste_b) for ligne in donnees.lignes][1:3] == [
        ("B-C_A", "B", "C"),
        ("B-C_B", "B", "C"),
    ]
    assert donnees.avertissements == [
        "Poste X (ligne C-X) absent de la feuille « postes » : ajouté sans coordonnées."
    ]
    (historique,) = donnees.historique
    assert (historique.ligne_id, historique.debut, historique.fin) == (
        "A-B",
        DEBUT_2025 + H,
        DEBUT_2025 + 3 * H,
    )
    assert historique.source == Source.HISTORIQUE and historique.etat == "consignee"
    (prevue,) = donnees.previsionnel
    assert (prevue.ligne_id, prevue.debut, prevue.fin, prevue.reference) == (
        "B-C_A",
        DEBUT_2027 + 8 * H,
        DEBUT_2027 + 11 * H,
        "EVT-001",
    )
    assert len(donnees.transits) == 7  # une case vide ignorée
    assert [c.numero for c in donnees.contraintes_texte] == [1, 2]
    assert donnees.reprises == {"B": {"hiver": 10, "ete": 8}, "C": {"hiver": 5}}
    assert [(c.poste_id, c.semaine, c.valeur_mw) for c in donnees.consommations][:2] == [
        ("B", 1, 12.5),
        ("C", 1, 3),
    ]


def test_une_incoherence_entre_evenements_et_disponibilite_est_signalee(
    configuration: Configuration,
) -> None:
    incoherente = table_horaire(DEBUT_2027, 12, {"B-C_A": range(8, 10), "C-X": range(3, 4)})
    donnees = lire(configuration, classeur_fictif(lignes_dispo_prev=incoherente))
    constats = " | ".join(donnees.avertissements)
    assert "B-C_A : 1 h prévues indisponibles par un événement mais disponibles" in constats
    assert "C-X : 1 h indisponibles dans « lignes_dispo_prev » sans événement" in constats


def test_les_renommages_s_appliquent_partout(configuration: Configuration) -> None:
    donnees = lire(configuration, classeur_fictif(), renommages={"B": "Poste99"})
    assert "Poste99" in [p.nom for p in donnees.postes]
    assert donnees.previsionnel[0].ligne_id == "Poste99-C_A"
    assert {t.ligne_id for t in donnees.transits} >= {"A-Poste99", "Poste99-C_B"}
    assert "Poste99" in donnees.reprises


def test_les_renommages_s_appliquent_au_texte_des_contraintes(
    configuration: Configuration,
) -> None:
    # Un nom resté en clair peut aussi être cité dans le texte libre d'une contrainte.
    donnees = lire(configuration, classeur_fictif(), renommages={"fictif": "Poste99"})
    assert [t.texte for t in donnees.contraintes_texte] == [
        "Texte Poste99 n°1",
        "Texte Poste99 n°2",
    ]


def test_une_colonne_manquante_est_signalee(configuration: Configuration) -> None:
    with pytest.raises(ErreurImport, match="colonnes absentes : Latitude"):
        lire(configuration, classeur_fictif(postes=[["name", "Longitude"], ["A", 9.4]]))


# --- Topologie générée ------------------------------------------------------------------------


def test_la_topologie_generee_est_une_configuration_valide(configuration: Configuration) -> None:
    donnees = lire(configuration, classeur_fictif())
    sources = deviner_sources(donnees)
    parametres = configuration.imports.reference_edf
    contenu = construire_reseau(
        donnees, parametres, configuration.reseau, nom="Test", sources=sources
    )
    reseau = ConfigReseau.model_validate(contenu)

    assert sources == ["A", "X"]  # absents de la matrice des consommations
    assert reseau.postes_par_id["A"].type == "centrale"
    assert reseau.postes_par_id["B"].reprise_mw == {"hiver": 10, "ete": 8}
    a, c = reseau.postes_par_id["A"], reseau.postes_par_id["C"]
    assert a.y < c.y and a.x > c.x  # A est au nord-est de C
    assert reseau.fond_carte is not None
    assert reseau.fond_carte.polygones
    assert reseau.postes_par_id["X"].x is None
    assert tracer_lignes(reseau)["C-X"] == []
    # 0,40° de latitude (44,5 km) et 0,30° de longitude à 42,5° N (24,6 km) : 50,8 km.
    assert reseau.lignes_par_id["A-B"].longueur_km == pytest.approx(50.8, abs=0.1)


def test_le_script_produit_une_configuration_et_une_base(
    configuration: Configuration, tmp_path: Path
) -> None:
    classeur = tmp_path / "reference.xlsx"
    classeur.write_bytes(classeur_fictif())
    sortie = tmp_path / "prive"

    assert importer_reference([str(classeur), "--sortie", str(sortie), "--sources", "A"]) == 0

    generee = charger_configuration(sortie / "config")
    assert generee.contraintes.regles == []
    with connexion_base(generee.application.base_de_donnees.chemin) as connexion:
        assert depot.compter_periodes(connexion) == {"historique": 1, "previsionnel": 1}
        assert len(depot.lire_contraintes_texte(connexion)["A-B"]) == 2
        assert depot.lire_consommations_semaine(connexion, 2) == {"B": 13, "C": 3.5}

        maintenant = datetime(2028, 1, 1)
        manque = etat_reseau_a(connexion, generee, datetime(2026, 12, 10), maintenant)
        assert manque.temporalite is None and not manque.lignes and not manque.contraintes

        historique = etat_reseau_a(connexion, generee, DEBUT_2025, maintenant)
        assert historique.temporalite == Source.HISTORIQUE
        assert historique.lignes[0].source == Source.HISTORIQUE  # disponible selon le classeur

        previsionnel = etat_reseau_a(connexion, generee, DEBUT_2027 + 8 * H, maintenant)
        assert previsionnel.temporalite == Source.PREVISIONNEL
        assert not previsionnel.lignes[1].en_service
        fin_annoncee = etat_reseau_a(connexion, generee, DEBUT_2027 + 10 * H, maintenant)
        assert not fin_annoncee.lignes[1].en_service  # dernier créneau coché dans Excel


def test_les_postes_trop_proches_sont_ecartes() -> None:
    from backend.app.imports.cartographie import ecarter_positions

    positions = ecarter_positions({"A": (100, 100), "B": (101, 100), "C": (500, 500)}, 40)
    ax, ay = positions["A"]
    bx, by = positions["B"]
    assert ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5 >= 40
    assert positions["C"] == (500, 500)  # un poste isolé ne bouge pas
    assert (ax + bx) / 2 == pytest.approx(100.5)  # écartement symétrique


def test_les_liaisons_de_secours_renseignees_sont_appliquees(tmp_path: Path) -> None:
    from scripts.importer_reference_edf import appliquer_liaisons_secours, lire_liaisons_secours

    fichier = tmp_path / "liaisons_secours.txt"
    fichier.write_text("# réponse du coach\nA=B,C\n", encoding="utf-8")
    liaisons = lire_liaisons_secours(fichier)
    reseau = {"postes": [{"id": "A"}, {"id": "B"}]}
    assert appliquer_liaisons_secours(reseau, liaisons) == ["C"]  # C est inconnu
    assert reseau["postes"][0]["secours_depuis"] == ["B", "C"]
    assert lire_liaisons_secours(tmp_path / "absent.txt") == {}
