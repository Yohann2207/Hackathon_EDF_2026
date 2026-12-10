"""Tests de la simulation interactive : ajouts d'ouvrages et règle « ne pas isoler une source ».

Dans le réseau de démonstration, l'interconnexion MARIN (P11) n'est reliée que par L12 :
la couper isolerait cette source.
"""

from __future__ import annotations

import sqlite3

import pytest

from backend.app.models.config import ConfigReseau, Configuration
from backend.app.models.domaine import LigneAjoutee, PosteAjoute, Source
from backend.app.services.simulation import ErreurSimulation, etendre_reseau, simuler
from backend.app.services.topologie import sources_isolees
from tests.outils import MAINTENANT
from tests.test_topologie import aretes


@pytest.fixture
def configuration(configuration: Configuration) -> Configuration:
    """Configuration de test complétée de deux emplacements de simulation (positions libres).

    Le réseau de démonstration n'en déclare pas : ses postes sont fictifs, et les emplacements
    réels (communes de Corse) ne concernent que le profil EDF.
    """
    donnees = configuration.reseau.model_dump()
    donnees["emplacements"] = [
        {"id": "E01", "nom": "EMPLACEMENT NORD", "x": 470, "y": 160},
        {"id": "E06", "nom": "EMPLACEMENT SUD", "x": 930, "y": 1080},
    ]
    return configuration.model_copy(update={"reseau": ConfigReseau.model_validate(donnees)})


# --- Parcours de graphe -----------------------------------------------------------------------


def test_une_source_sans_ligne_est_isolee() -> None:
    assert sources_isolees("SAB", aretes("AB"), ["S"]) == {"S"}


def test_une_source_reliee_n_est_pas_isolee() -> None:
    assert sources_isolees("SAB", aretes("SA", "AB"), ["S"]) == set()


# --- Réseau étendu ----------------------------------------------------------------------------


def test_un_poste_ajoute_prend_la_position_de_son_emplacement(
    configuration: Configuration,
) -> None:
    reseau = etendre_reseau(configuration.reseau, [PosteAjoute(id="N1", emplacement_id="E06")])
    poste = reseau.postes_par_id["N1"]
    emplacement = configuration.reseau.emplacements_par_id["E06"]
    assert (poste.nom, poste.x, poste.y) == (emplacement.nom, emplacement.x, emplacement.y)
    assert not reseau.types_postes[poste.type].est_source
    assert poste.tension_kv == min(configuration.reseau.niveaux_tension)


def test_une_ligne_ajoutee_relie_deux_postes(configuration: Configuration) -> None:
    ligne = LigneAjoutee(id="N-L1", poste_a="P04", poste_b="P11")
    reseau = etendre_reseau(configuration.reseau, lignes_ajoutees=[ligne])
    assert reseau.lignes_par_id["N-L1"].nom == "SIROCCO - MARIN"


@pytest.mark.parametrize(
    ("postes", "lignes", "message"),
    [
        ([PosteAjoute(id="N1", emplacement_id="E99")], [], "Emplacement inconnu"),
        (
            [
                PosteAjoute(id="N1", emplacement_id="E01"),
                PosteAjoute(id="N2", emplacement_id="E01"),
            ],
            [],
            "déjà occupé",
        ),
        ([], [LigneAjoutee(id="N-L1", poste_a="P01", poste_b="P99")], "poste inconnu"),
        ([], [LigneAjoutee(id="L01", poste_a="P01", poste_b="P03")], "en double"),
    ],
)
def test_un_ajout_incoherent_est_refuse(
    configuration: Configuration,
    postes: list[PosteAjoute],
    lignes: list[LigneAjoutee],
    message: str,
) -> None:
    with pytest.raises(ErreurSimulation, match=message):
        etendre_reseau(configuration.reseau, postes, lignes)


# --- Règle « ne pas isoler une source » --------------------------------------------------------


def test_couper_la_seule_ligne_d_une_source_est_refuse(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    with pytest.raises(ErreurSimulation, match=r"MARIN \(P11\)"):
        simuler(connexion, configuration, MAINTENANT, MAINTENANT, hors_service=["L12"])


def test_creer_un_chemin_puis_couper_est_autorise(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    nouvelle = LigneAjoutee(id="N-L1", poste_a="P04", poste_b="P11")
    etat = simuler(
        connexion,
        configuration,
        MAINTENANT,
        MAINTENANT,
        hors_service=["L12"],
        lignes_ajoutees=[nouvelle],
    )
    assert etat.simulation
    ajoutee = next(e for e in etat.lignes if e.ligne_id == "N-L1")
    assert (ajoutee.en_service, ajoutee.source) == (True, Source.SIMULATION)


def test_un_poste_ajoute_peut_servir_de_nouveau_chemin(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    etat = simuler(
        connexion,
        configuration,
        MAINTENANT,
        MAINTENANT,
        hors_service=["L12"],
        postes_ajoutes=[PosteAjoute(id="N1", emplacement_id="E06")],
        lignes_ajoutees=[
            LigneAjoutee(id="N-L1", poste_a="P04", poste_b="N1"),
            LigneAjoutee(id="N-L2", poste_a="N1", poste_b="P11"),
        ],
    )
    assert {"N-L1", "N-L2"} <= {e.ligne_id for e in etat.lignes}
    assert "TOPO-HT-N1" not in {c.id for c in etat.contraintes}


def test_un_poste_ajoute_non_relie_est_hors_tension(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    postes = [PosteAjoute(id="N1", emplacement_id="E06")]
    etat = simuler(connexion, configuration, MAINTENANT, MAINTENANT, postes_ajoutes=postes)
    assert "TOPO-HT-N1" in {c.id for c in etat.contraintes}


def test_la_regle_peut_etre_desactivee(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    contraintes = configuration.contraintes
    regles = contraintes.simulation.model_copy(update={"interdire_isolement_source": False})
    sans_regle = configuration.model_copy(
        update={"contraintes": contraintes.model_copy(update={"simulation": regles})}
    )
    etat = simuler(connexion, sans_regle, MAINTENANT, MAINTENANT, hors_service=["L12"])
    assert etat.simulation


# --- Emplacements du profil EDF (communes) ----------------------------------------------------


def test_les_communes_deviennent_des_emplacements_hors_homonymes_d_un_poste() -> None:
    from backend.app.imports.cartographie import Lieu
    from backend.app.imports.reference_edf import _emplacements

    lieux = [
        (Lieu("Village-d'en-Haut", (9.0, 42.0), code="2B999", population=120), (10.0, 20.0)),
        (Lieu("Poste Témoin", (9.1, 42.1), code="2A998"), (30.0, 40.0)),
    ]
    assert _emplacements(lieux, ["POSTE-TEMOIN"]) == [
        {
            "id": "C2B999",
            "nom": "Village-d'en-Haut",
            "x": 10.0,
            "y": 20.0,
            "population": 120,
            "longitude": 9.0,
            "latitude": 42.0,
        }
    ]


# --- Informations saisies pour un poste ajouté ---------------------------------------------------


def test_les_infos_saisies_alimentent_le_bilan_de_secours(
    connexion: sqlite3.Connection, configuration: Configuration
) -> None:
    # Un poste ajouté relié par une seule ligne : sa perte le couperait (risque N-1), et son
    # secours (5 MW) ne couvre pas sa consommation saisie (20 MW).
    poste = PosteAjoute(
        id="N1",
        emplacement_id="E06",
        nom="NOUVEAU POSTE",
        consommation_mw=20,
        reprise_mw={"hiver": 5, "ete": 5},
    )
    etat = simuler(
        connexion,
        configuration,
        MAINTENANT,
        MAINTENANT,
        postes_ajoutes=[poste],
        lignes_ajoutees=[LigneAjoutee(id="N-L1", poste_a="P04", poste_b="N1")],
    )
    risque = next(r for r in etat.risques_n1 if r.ligne_id == "N-L1")
    assert risque.postes_coupes == ["N1"]
    bilan = risque.bilans[0]
    assert (bilan.consommation_mw, bilan.reprise_mw, bilan.deficit_mw) == (20, 5, 15)
    assert risque.deficit_total_mw == 15


def test_le_nom_saisi_remplace_celui_de_l_emplacement(configuration: Configuration) -> None:
    ajout = PosteAjoute(id="N1", emplacement_id="E06", nom="MON POSTE")
    reseau = etendre_reseau(configuration.reseau, [ajout])
    assert reseau.postes_par_id["N1"].nom == "MON POSTE"


def test_une_consommation_negative_est_refusee() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        PosteAjoute(id="N1", emplacement_id="E06", consommation_mw=-1)
    with pytest.raises(ValidationError):
        PosteAjoute(id="N1", emplacement_id="E06", reprise_mw={"hiver": -2})
