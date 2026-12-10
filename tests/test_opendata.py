"""Tests du service open data (système électrique, couches de la carte), sans appel réseau.

Les fichiers open data sont remplacés par de petits fichiers fictifs écrits dans tmp_path,
et la lecture en direct (temps réel, eCorsicaWatt) est désactivée.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from backend.app.models.config import ConfigOpenData, ConfigReseau, Configuration
from backend.app.services import opendata

FUSEAU = "Europe/Paris"


def config_open_data(dossier: Path) -> ConfigOpenData:
    """Fichiers fictifs : deux heures (2023, 2024), un bilan, un registre, un tronçon HTA."""
    horaire = dossier / "horaire.csv"
    horaire.write_text(
        "date_heure,production_totale_mw,thermique_mw,hydraulique_mw,micro_hydraulique_mw,"
        "photovoltaique_mw,eolien_mw,bioenergies_mw,importations_mw,cout_moyen_de_production_eur_mwh\n"
        # 11 h UTC = 12 h à Paris en hiver.
        "2023-01-15T11:00:00+00:00,300,100,50,10,40,0,0,100,150\n"
        "2024-01-15T11:00:00+00:00,300,150,50,0,-2,0,0,100,\n",
        encoding="utf-8",
    )
    annuel = dossier / "annuel.json"
    annuel.write_text(
        json.dumps({"annees": {"2023": {"total_mwh": 2261000, "part_enr": 38.4, "co2_kt": 546}}}),
        encoding="utf-8",
    )
    registre = dossier / "registre.json"
    registre.write_text(
        json.dumps(
            {
                "communes": {
                    "2A004": {"installations": 3, "filieres_mw": {"Solaire": 2, "Hydraulique": 6}}
                }
            }
        ),
        encoding="utf-8",
    )
    hta = dossier / "hta.geojson"
    hta.write_text(
        json.dumps(
            {
                "features": [
                    {
                        "properties": {"nature": "souterrain"},
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[9.0, 42.0], [9.1, 42.0]],
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return ConfigOpenData.model_validate(
        {
            "fichiers": {
                "production_horaire": horaire,
                "production_annuelle": annuel,
                "production_installee": registre,
                "reseau_hta": hta,
            },
            "temps_reel": {"actif": False},
            "filieres": {
                "thermique": {"libelle": "Thermique", "couleur": "#8c6d62"},
                "importations": {"libelle": "Câbles", "couleur": "#6a4ce2"},
                "hydraulique": {
                    "libelle": "Hydraulique",
                    "couleur": "#257de0",
                    "enr": True,
                    "registre": ["Hydraulique"],
                },
                "photovoltaique": {
                    "libelle": "Solaire",
                    "couleur": "#fbb315",
                    "enr": True,
                    "registre": ["Solaire"],
                },
            },
            "reseau_hta": {"souterrain": {"libelle": "HTA souterrain", "couleur": "#7d8b99"}},
        }
    )


@pytest.fixture
def config(tmp_path: Path) -> ConfigOpenData:
    return config_open_data(tmp_path)


def test_mesure_a_l_heure_demandee(config: ConfigOpenData) -> None:
    production = opendata.production_a(datetime(2023, 1, 15, 12, 30), config, FUSEAU)
    assert production is not None and production.source == "mesure_horaire"
    assert production.total_mw == 300  # micro-hydraulique additionnée à l'hydraulique
    assert {f.filiere: f.mw for f in production.filieres}["hydraulique"] == 60
    assert production.part_enr == pytest.approx(100 * (60 + 40) / 300, abs=0.1)
    assert production.cout_eur_mwh == 150


def test_hors_periode_on_prend_le_meme_jour_de_la_derniere_annee(config: ConfigOpenData) -> None:
    production = opendata.production_a(datetime(2027, 1, 15, 12, 0), config, FUSEAU)
    assert production is not None and production.source == "reference"
    assert production.date_mesure == datetime(2024, 1, 15, 12, 0)
    # Une production négative (consommation des onduleurs la nuit) compte pour zéro.
    assert "photovoltaique" not in {f.filiere for f in production.filieres}
    assert production.cout_eur_mwh is None


def test_sans_mesure_ce_jour_la_pas_de_production(config: ConfigOpenData) -> None:
    assert opendata.production_a(datetime(2027, 6, 1, 12, 0), config, FUSEAU) is None


def test_bilan_de_la_derniere_annee_publiee(config: ConfigOpenData) -> None:
    bilan = opendata.bilan_annuel(2027, config)
    assert bilan is not None and (bilan.annee, bilan.total_gwh, bilan.co2_kt) == (2023, 2261, 546)
    assert opendata.bilan_annuel(2010, config) is None


def test_sans_temps_reel_pas_de_signal(config: ConfigOpenData) -> None:
    assert opendata.signal_ecorsicawatt(datetime(2026, 12, 10, 12), config, FUSEAU) is None


def reseau_avec_commune(projection: bool) -> ConfigReseau:
    return ConfigReseau.model_validate(
        {
            "nom": "test",
            "types_postes": {"poste": {"libelle": "Poste"}},
            "niveaux_tension": {90: {"libelle": "90 kV", "epaisseur": 3}},
            "postes": [{"id": "A", "nom": "A", "type": "poste", "tension_kv": 90}],
            "lignes": [],
            "emplacements": [{"id": "C2A004", "nom": "Ajaccio", "x": 10, "y": 20}],
            "projection": (
                {
                    "longitude_min": 9.0,
                    "latitude_max": 42.0,
                    "echelle": 100,
                    "correction": 1,
                    "marge": 0,
                }
                if projection
                else None
            ),
        }
    )


def test_production_installee_par_commune(config: ConfigOpenData) -> None:
    [commune] = opendata.production_installee(reseau_avec_commune(False), config)
    assert (commune.commune, commune.x, commune.y, commune.total_mw) == ("Ajaccio", 10, 20, 8)
    assert [(f.filiere, f.mw) for f in commune.filieres] == [
        ("hydraulique", 6),
        ("photovoltaique", 2),
    ]


def test_reseau_hta_projete_seulement_avec_une_projection(config: ConfigOpenData) -> None:
    assert opendata.reseau_hta(reseau_avec_commune(False), config) == []
    [trace] = opendata.reseau_hta(reseau_avec_commune(True), config)
    assert trace.nature == "souterrain"
    assert trace.points == [(0.0, 0.0), (10.0, 0.0)]


def test_les_fichiers_du_depot_sont_lisibles(configuration: Configuration) -> None:
    """Les données téléchargées (data/opendata) se chargent avec la configuration du dépôt."""
    hors_ligne = configuration.opendata.model_copy(
        update={"temps_reel": configuration.opendata.temps_reel.model_copy(update={"actif": False})}
    )
    production = opendata.production_a(datetime(2027, 8, 10, 14, 0), hors_ligne, FUSEAU)
    assert production is not None and production.source == "reference"
    assert (
        production.total_mw > 100
    )  # ordre de grandeur de la pointe corse : quelques centaines de MW
