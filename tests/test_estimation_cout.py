"""Tests de l'estimation du coût d'une nouvelle liaison.

Île fictive : un carré de terre (longitudes 9,0 à 9,2) et, dedans, une réserve naturelle
(longitudes 9,05 à 9,10). Le relief est simulé : aucun appel réseau.
"""

from __future__ import annotations

import sqlite3

import pytest

from backend.app.models.config import ConfigCouts, ConfigReseau, Configuration
from backend.app.models.domaine import LigneAjoutee
from backend.app.services.estimation_cout import (
    ALERTE_SANS_GPS,
    ErreurEstimation,
    estimer_ligne,
    km_par_unite_schema,
)
from backend.app.services.geographie import Geographie, ZoneProtegee, distance_km
from backend.app.services.relief import ProfilRelief
from backend.app.services.simulation import ErreurSimulation, simuler
from tests.outils import MAINTENANT

TERRE = (((9.0, 42.0), (9.2, 42.0), (9.2, 42.2), (9.0, 42.2), (9.0, 42.0)),)
RESERVE = ZoneProtegee(
    nature="Réserve naturelle",
    nom="RÉSERVE TEST",
    polygones=((((9.05, 42.0), (9.10, 42.0), (9.10, 42.2), (9.05, 42.2), (9.05, 42.0)),),),
    emprise=(9.05, 42.0, 9.10, 42.2),
)
GEOGRAPHIE = Geographie(terre=(TERRE,), zones=(RESERVE,))

COUTS = ConfigCouts.model_validate(
    {
        "coefficient_detour": 1.0,
        "pas_echantillonnage_km": 0.1,
        "types_liaison": {
            "aerienne": {"libelle": "Aérienne", "cout_km": {90: 1.0}},
            "souterraine": {"libelle": "Souterraine", "cout_km": {90: 4.0}},
        },
        "mer": {"libelle": "Mer", "cout_km": {90: 10.0}, "alerte": "Mer : {km} km"},
        "zones": {
            "protection_forte": {
                "libelle": "Protection forte",
                "natures": ["Réserve naturelle"],
                "multiplicateur": {"aerienne": 2.0, "souterraine": 1.5},
                "alerte": "Traverse {zones}",
            }
        },
        "relief": {
            "actif": True,
            "classes": [
                {"libelle": "Plaine", "jusqu_a_m_par_km": 20, "multiplicateur": 1.0},
                {"libelle": "Montagne", "multiplicateur": 1.5},
            ],
        },
    }
)


def reseau(*postes: tuple[str, float | None, float | None]) -> ConfigReseau:
    """Réseau minimal : postes (id, longitude, latitude), sans ligne."""
    return ConfigReseau.model_validate(
        {
            "nom": "test",
            "types_postes": {"poste": {"libelle": "Poste"}},
            "niveaux_tension": {90: {"libelle": "90 kV", "epaisseur": 3}},
            "postes": [
                {
                    "id": i,
                    "nom": i,
                    "type": "poste",
                    "tension_kv": 90,
                    "longitude": x,
                    "latitude": y,
                }
                for i, x, y in postes
            ],
            "lignes": [],
        }
    )


def plat(_a: tuple[float, float], _b: tuple[float, float]) -> ProfilRelief:
    return ProfilRelief(denivele_positif_m=0, denivele_negatif_m=0, altitude_max_m=10)


def estimer(
    a: tuple[float, float], b: tuple[float, float], type_liaison: str = "aerienne", relief=plat
):
    r = reseau(("A", *a), ("B", *b))
    ligne = LigneAjoutee(id="N1", poste_a="A", poste_b="B", type_liaison=type_liaison)
    return estimer_ligne(ligne, 90, r, COUTS, GEOGRAPHIE, relief)


def test_une_ligne_a_terre_hors_zone_coute_le_prix_au_km() -> None:
    estimation = estimer((9.12, 42.1), (9.18, 42.1))
    attendu = distance_km((9.12, 42.1), (9.18, 42.1))
    assert estimation.longueur_km == pytest.approx(attendu, abs=0.01)
    assert estimation.cout == pytest.approx(attendu * 1.0, rel=0.01)
    assert estimation.km_mer == 0 and estimation.zones == [] and estimation.alertes == []


def test_la_zone_protegee_traversee_applique_son_multiplicateur() -> None:
    # De 9,02 à 9,12 : 50 % du tracé dans la réserve (9,05 → 9,10), multiplié par 2.
    estimation = estimer((9.02, 42.1), (9.12, 42.1))
    longueur = estimation.longueur_km or 0
    assert estimation.zones[0].km == pytest.approx(longueur / 2, rel=0.05)
    assert estimation.zones[0].noms == ["RÉSERVE TEST"]
    assert estimation.cout == pytest.approx(longueur * 1.5, rel=0.05)
    assert estimation.alertes == ["Traverse RÉSERVE TEST"]


def test_un_troncon_en_mer_est_un_cable_sous_marin() -> None:
    # De 9,15 à 9,25 : la moitié est au-delà de la côte (9,2).
    estimation = estimer((9.15, 42.1), (9.25, 42.1))
    longueur = estimation.longueur_km or 0
    assert estimation.km_mer == pytest.approx(longueur / 2, rel=0.05)
    assert estimation.cout == pytest.approx(longueur / 2 * 1.0 + longueur / 2 * 10.0, rel=0.05)
    assert any(alerte.startswith("Mer") for alerte in estimation.alertes)


def test_le_souterrain_et_le_relief_augmentent_le_cout() -> None:
    def montagne(_a, _b):
        return ProfilRelief(denivele_positif_m=800, denivele_negatif_m=700, altitude_max_m=1500)

    aerienne = estimer((9.12, 42.1), (9.18, 42.1))
    souterraine = estimer((9.12, 42.1), (9.18, 42.1), "souterraine", montagne)
    assert souterraine.relief is not None and souterraine.relief.classe == "Montagne"
    assert souterraine.cout == pytest.approx((aerienne.cout or 0) * 4.0 * 1.5, rel=0.01)


def test_relief_indisponible_est_signale() -> None:
    estimation = estimer((9.12, 42.1), (9.18, 42.1), relief=lambda _a, _b: None)
    assert estimation.relief is None
    assert any("Relief non pris en compte" in alerte for alerte in estimation.alertes)


def test_un_type_de_liaison_inconnu_est_refuse() -> None:
    with pytest.raises(ErreurEstimation, match="Type de liaison inconnu"):
        estimer((9.12, 42.1), (9.18, 42.1), "telepathique")


# --- Réseau de démonstration (sans GPS) -------------------------------------------------------


def test_sans_gps_la_longueur_vient_de_l_echelle_du_schema(configuration: Configuration) -> None:
    echelle = km_par_unite_schema(configuration.reseau)
    assert echelle is not None and 0.05 < echelle < 0.5  # environ 0,1 km par unité du schéma
    ligne = LigneAjoutee(id="N1", poste_a="P04", poste_b="P11", type_liaison="souterraine")
    estimation = estimer_ligne(
        ligne, 90, configuration.reseau, configuration.couts, GEOGRAPHIE, plat
    )
    assert estimation.geographie_connue is False
    assert estimation.alertes == [ALERTE_SANS_GPS]
    assert estimation.cout and estimation.cout > 0


def test_la_simulation_renvoie_l_estimation_des_lignes_ajoutees(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    ligne = LigneAjoutee(id="N1", poste_a="P04", poste_b="P11")
    etat = simuler(connexion, configuration, MAINTENANT, MAINTENANT, lignes_ajoutees=[ligne])
    assert [e.ligne_id for e in etat.estimations] == ["N1"]
    assert etat.estimations[0].type_liaison == configuration.couts.type_par_defaut

    inconnue = LigneAjoutee(id="N2", poste_a="P04", poste_b="P11", type_liaison="inconnu")
    with pytest.raises(ErreurSimulation, match="Type de liaison inconnu"):
        simuler(connexion, configuration, MAINTENANT, MAINTENANT, lignes_ajoutees=[inconnue])


def test_les_points_sans_donnee_d_altitude_sont_ignores() -> None:
    from backend.app.services.relief import profil_depuis_altitudes

    profil = profil_depuis_altitudes([10.0, 50.0, -99999.0, 30.0, 80.0])
    assert (profil.denivele_positif_m, profil.denivele_negatif_m) == (90.0, 20.0)
    assert profil.altitude_max_m == 80.0
