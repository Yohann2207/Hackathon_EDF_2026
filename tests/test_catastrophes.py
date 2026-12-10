"""Tests de la simulation de catastrophes naturelles : types configurables et lignes sinistrées."""

from __future__ import annotations

import sqlite3

import pytest

from backend.app.models.config import Configuration, ReglesSimulation, TypeCatastrophe
from backend.app.services.realimentation import proposer_realimentation
from backend.app.services.simulation import ErreurSimulation, simuler
from tests.outils import MAINTENANT, date
from tests.test_api import client_connecte

INSTANT = date("2026-12-10T10:00")


def test_les_quatre_catastrophes_sont_proposees_par_defaut(configuration: Configuration) -> None:
    ids = [c.id for c in configuration.contraintes.simulation.catastrophes]
    assert ids == ["inondation_torrentielle", "feu_foret", "mouvement_terrain", "risque_littoral"]


def test_une_catastrophe_incoherente_est_refusee() -> None:
    base = {"id": "x", "libelle": "X", "couleur": "#112233"}
    with pytest.raises(ValueError, match="rayon_km_min"):
        TypeCatastrophe(**base, rayon_km_defaut=50, rayon_km_min=1, rayon_km_max=10)
    with pytest.raises(ValueError, match="ne touche ni postes ni lignes"):
        TypeCatastrophe(
            **base,
            rayon_km_defaut=5,
            rayon_km_min=1,
            rayon_km_max=10,
            touche_postes=False,
            touche_lignes=False,
        )


def test_des_catastrophes_en_double_sont_refusees() -> None:
    type_catastrophe = {
        "id": "feu",
        "libelle": "Feu",
        "couleur": "#112233",
        "rayon_km_defaut": 5,
        "rayon_km_min": 1,
        "rayon_km_max": 10,
    }
    with pytest.raises(ValueError, match="en double"):
        ReglesSimulation(catastrophes=[type_catastrophe, type_catastrophe])


def test_une_coupure_volontaire_ne_peut_pas_isoler_une_source(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    # MARIN (P11), une interconnexion, n'est reliée que par L12.
    with pytest.raises(ErreurSimulation, match="MARIN"):
        simuler(connexion, configuration, INSTANT, MAINTENANT, hors_service=["L12"])


def test_une_catastrophe_peut_isoler_une_source(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    etat = simuler(connexion, configuration, INSTANT, MAINTENANT, lignes_sinistrees=["L12"])
    l12 = next(ligne for ligne in etat.lignes if ligne.ligne_id == "L12")
    assert not l12.en_service and etat.simulation


def test_une_ligne_sinistree_inconnue_est_refusee(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    with pytest.raises(ErreurSimulation, match="L99"):
        simuler(connexion, configuration, INSTANT, MAINTENANT, lignes_sinistrees=["L99"])


def chemins(connexion: sqlite3.Connection, configuration: Configuration, **scenario):
    return proposer_realimentation(connexion, configuration, INSTANT, MAINTENANT, "P04", **scenario)


def test_la_realimentation_ne_referme_pas_un_ouvrage_sinistre(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    # SIROCCO (P04) n'a que L02 et L03. L02 détruite : seule L03 (consignée) peut se refermer.
    resultat = chemins(connexion, configuration, lignes_sinistrees=["L02"], hors_service=["L03"])
    assert [p.lignes_a_fermer for p in resultat.propositions] == [["L03"]]


def test_sans_ouvrage_refermable_il_n_y_a_aucun_chemin(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    resultat = chemins(connexion, configuration, lignes_sinistrees=["L02", "L03"])
    assert resultat.statut == "aucun_chemin"


def catastrophe(*lignes: str) -> dict:
    return {"id": "CAT-1", "type": "feu_foret", "x": 0, "y": 0, "rayon_km": 10, "lignes": lignes}


def test_api_simulation_avec_catastrophe(configuration: Configuration, monkeypatch) -> None:
    corps = {"instant": "2026-12-10T10:00", "catastrophes": [catastrophe("L12")]}
    with client_connecte(configuration, monkeypatch) as client:
        # L12 isole la source MARIN : accepté pour une catastrophe, refusé pour une coupure.
        assert client.post("/api/simulation", json=corps).status_code == 200
        assert (
            client.post("/api/simulation", json={"lignes_hors_service": ["L12"]}).status_code == 422
        )
        inconnue = {"catastrophes": [catastrophe("L99")]}
        assert client.post("/api/simulation", json=inconnue).status_code == 422
        publique = client.get("/api/config").json()
        assert len(publique["regles_simulation"]["catastrophes"]) == 4


def test_une_catastrophe_se_sauvegarde_avec_le_scenario(
    configuration: Configuration, monkeypatch
) -> None:
    scenario = {"catastrophes": [catastrophe("L12")]}
    with client_connecte(configuration, monkeypatch) as client:
        sauvegarde = client.post(
            "/api/scenarios",
            json={"nom": "Feu", "instant": "2026-12-10T10:00", "scenario": scenario},
        )
        assert sauvegarde.status_code == 201, sauvegarde.text
        assert sauvegarde.json()["scenario"]["catastrophes"][0]["lignes"] == ["L12"]
