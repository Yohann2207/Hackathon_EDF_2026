"""Tests de la vue 3D : postes, lignes (sens du courant) et relief projeté sur le schéma."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from backend.app.db import depot
from backend.app.models.config import ConfigReseau, Configuration, ProjectionCarte
from backend.app.models.domaine import Transit
from backend.app.services.carte3d import carte3d, relief
from tests.outils import MAINTENANT, date


def test_sens_du_courant_et_puissance_des_postes(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    # L12 relie OSTRO (P05) à MARIN (P11, source) : un transit négatif va de MARIN vers OSTRO.
    with connexion:
        depot.enregistrer_transits(
            connexion, [Transit(ligne_id="L12", horodatage=date("2026-12-10T11:50"), valeur_mw=-42)]
        )
    vue = carte3d(connexion, configuration, MAINTENANT, MAINTENANT)
    l12 = next(ligne for ligne in vue.lignes if ligne.id == "L12")
    assert l12.transit_mw == -42 and l12.en_service
    marin = next(p for p in vue.postes if p.id == "P11")
    assert marin.source and marin.puissance_mw == 42  # puissance injectée par la source
    assert vue.relief is None  # réseau de démonstration : pas de projection GPS
    assert vue.transits_de_reference is None


def test_sans_transit_a_l_instant_on_reprend_la_derniere_annee_mesuree(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    with connexion:
        depot.enregistrer_transits(
            connexion, [Transit(ligne_id="L01", horodatage=date("2025-06-01T10:00"), valeur_mw=12)]
        )
    vue = carte3d(connexion, configuration, date("2027-06-01T10:00"), MAINTENANT)
    assert vue.transits_de_reference == date("2025-06-01T10:00")
    assert next(ligne for ligne in vue.lignes if ligne.id == "L01").transit_mw == 12


def test_le_relief_est_projete_dans_le_repere_du_schema(
    configuration: Configuration, tmp_path: Path
) -> None:
    grille = tmp_path / "relief.json"
    grille.write_text(
        json.dumps(
            {
                "longitude_min": 9.0,
                "latitude_max": 42.0,
                "pas_degres": 0.1,
                "nx": 2,
                "ny": 2,
                "altitudes_m": [0, 100, 200, 300],
                "emprise_orthophoto": [9.0, 41.9, 9.1, 42.0],
            }
        ),
        encoding="utf-8",
    )
    image = tmp_path / "ortho.jpg"
    image.write_bytes(b"jpeg")
    donnees = configuration.reseau.model_dump()
    donnees["projection"] = {
        "longitude_min": 9.0,
        "latitude_max": 42.0,
        "echelle": 1000,
        "correction": 0.5,
        "marge": 10,
    }
    fichiers = configuration.opendata.fichiers.model_copy(
        update={"relief": grille, "orthophoto": image}
    )
    config = configuration.model_copy(
        update={
            "reseau": ConfigReseau.model_validate(donnees),
            "opendata": configuration.opendata.model_copy(update={"fichiers": fichiers}),
        }
    )
    vue = relief(config)
    assert vue is not None
    assert (vue.x_min, vue.y_min) == (10, 10)
    assert (vue.pas_x, vue.pas_y) == (50, 100)  # 0,1° × 0,5 × 1000 ; 0,1° × 1000
    assert (
        vue.unites_par_metre
        == ProjectionCarte(
            longitude_min=0, latitude_max=0, echelle=1000, correction=1, marge=0
        ).echelle
        / 111_195
    )
    assert vue.orthophoto is not None
    assert (vue.orthophoto.x_max, vue.orthophoto.y_max) == (60, 110)


def test_une_simulation_sauvegardee_s_affiche_en_3d(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    from backend.app.models.api import ContenuScenario
    from backend.app.models.domaine import LigneAjoutee

    contenu = ContenuScenario(
        lignes_hors_service=["L12"],
        lignes_ajoutees=[LigneAjoutee(id="SIM-L1", poste_a="P04", poste_b="P11")],
    )
    with connexion:
        scenario = depot.enregistrer_scenario(
            connexion, "Câble vers MARIN", MAINTENANT, contenu, cree_le=MAINTENANT
        )
    vue = carte3d(connexion, configuration, date("2030-01-01T10:00"), MAINTENANT, scenario)
    assert vue.scenario == "Câble vers MARIN"
    assert vue.instant == MAINTENANT  # instant du scénario, pas celui de la frise
    lignes = {ligne.id: ligne for ligne in vue.lignes}
    assert lignes["SIM-L1"].simule and lignes["SIM-L1"].en_service
    assert not lignes["L12"].en_service and not lignes["L12"].simule
