"""Tests de la recherche de chemin de réalimentation (graphe pur, service et API)."""

from __future__ import annotations

import pytest

pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from backend.app.db import depot
from backend.app.models.config import ConfigReseau, Configuration
from backend.app.models.domaine import ConsommationPoste, Transit
from backend.app.services.chemins_realimentation import (
    Liaison,
    chemins_alternatifs,
    plus_court_chemin,
)
from backend.app.services.realimentation import proposer_realimentation
from backend.app.services.simulation import ErreurSimulation
from tests.outils import MAINTENANT, date
from tests.test_api import client_connecte

# --- Graphe pur ---------------------------------------------------------------------------


def liaison(id: str, a: str, b: str, ouverte: bool = False, km: float = 10) -> Liaison:
    return Liaison(id, a, b, en_service=not ouverte, longueur_km=km)


def test_chemin_direct_par_une_ligne_a_fermer() -> None:
    chemin = plus_court_chemin("B", {"S"}, [liaison("L1", "S", "B", ouverte=True)])
    assert chemin is not None
    assert (chemin.postes, chemin.lignes, chemin.cout) == (("S", "B"), ("L1",), (1, 10))


def test_les_lignes_en_service_ne_coutent_aucune_manoeuvre() -> None:
    # B est relié à C (en service) ; seule C-S est à fermer : une seule manœuvre.
    liaisons = [liaison("L1", "B", "C"), liaison("L2", "C", "S", ouverte=True)]
    chemin = plus_court_chemin("B", {"S"}, liaisons)
    assert chemin is not None
    assert chemin.postes == ("S", "C", "B")
    assert chemin.cout[0] == 1


def test_on_minimise_les_manoeuvres_avant_la_longueur() -> None:
    # Une ligne fermée de 100 km vaut mieux que deux lignes à fermer de 1 km.
    liaisons = [
        liaison("LONG", "S", "B", ouverte=True, km=100),
        liaison("C1", "S", "X", ouverte=True, km=1),
        liaison("C2", "X", "B", ouverte=True, km=1),
    ]
    chemin = plus_court_chemin("B", {"S"}, liaisons)
    assert chemin is not None and chemin.lignes == ("LONG",)


def test_a_egalite_de_manoeuvres_la_ligne_la_plus_courte_gagne() -> None:
    liaisons = [liaison("A", "S", "B", True, km=50), liaison("B", "S", "B", True, km=20)]
    chemin = plus_court_chemin("B", {"S"}, liaisons)
    assert chemin is not None and chemin.lignes == ("B",)


def test_aucun_chemin_si_le_poste_est_isole() -> None:
    assert plus_court_chemin("B", {"S"}, [liaison("L1", "S", "A")]) is None


def test_une_ligne_interdite_n_est_pas_empruntee() -> None:
    liaisons = [liaison("A", "S", "B", True, km=10), liaison("B", "S", "B", True, km=20)]
    chemin = plus_court_chemin("B", {"S"}, liaisons, interdites={"A"})
    assert chemin is not None and chemin.lignes == ("B",)


def test_chemins_alternatifs_classes_par_cout() -> None:
    liaisons = [
        liaison("A", "S", "B", True, km=10),
        liaison("B", "S", "B", True, km=20),
        liaison("C1", "S", "X", True, km=5),
        liaison("C2", "X", "B", True, km=5),
    ]
    chemins = chemins_alternatifs("B", {"S"}, liaisons, maximum=5)
    assert [c.lignes for c in chemins] == [("A",), ("B",), ("C1", "C2")]
    assert chemins_alternatifs("B", {"S"}, liaisons, maximum=2) == chemins[:2]


# --- Service, sur le réseau fictif de démonstration -----------------------------------------


def chercher(connexion, configuration, poste, **scenario):
    return proposer_realimentation(
        connexion, configuration, date("2026-12-10T10:00"), MAINTENANT, poste, **scenario
    )


def test_un_poste_alimente_n_a_rien_a_faire(connexion, configuration) -> None:
    resultat = chercher(connexion, configuration, "P04")
    assert resultat.statut == "deja_alimente" and resultat.propositions == []


def test_reconnecter_un_poste_isole_par_deux_consignations(connexion, configuration) -> None:
    # SIROCCO (P04) n'est relié que par L02 et L03 : les consigner le coupe.
    resultat = chercher(connexion, configuration, "P04", hors_service=["L02", "L03"])

    assert resultat.statut == "chemin_trouve" and resultat.simulation
    meilleure, suivante = resultat.propositions
    # L02 (31 km) l'emporte sur L03 (33 km) : même nombre de manœuvres.
    assert (meilleure.rang, meilleure.lignes_a_fermer, meilleure.manoeuvres) == (1, ["L02"], 1)
    assert meilleure.postes == ["P03", "P04"] and meilleure.source_id == "P03"
    assert meilleure.postes_realimentes == ["P04"] and meilleure.postes_restant_hors_tension == []
    assert suivante.lignes_a_fermer == ["L03"]
    (etape,) = meilleure.etapes
    assert (etape.depuis, etape.vers, etape.a_fermer) == ("P03", "P04", True)


def test_les_postes_en_cascade_sont_realimentes_ensemble(connexion, configuration) -> None:
    # L05 et L06 consignées coupent PONENTE (P07) et SOLANO (P12), qui n'est relié qu'à lui.
    resultat = chercher(connexion, configuration, "P12", hors_service=["L05", "L06"])
    meilleure = resultat.propositions[0]
    assert meilleure.manoeuvres == 1
    assert meilleure.postes_realimentes == ["P07", "P12"]
    assert meilleure.postes[-2:] == ["P07", "P12"]


def test_les_contraintes_a_respecter_distinguent_les_nouvelles(connexion, configuration) -> None:
    resultat = chercher(connexion, configuration, "P04", hors_service=["L02", "L03"])
    contraintes = {c.contrainte.id: c.nouvelle for c in resultat.propositions[0].contraintes}
    # SIROCCO redevient alimenté mais en antenne (L03 reste hors service) : contrainte nouvelle.
    assert contraintes.get("TOPO-ANT-P04") is True
    assert "TOPO-HT-P04" not in contraintes


def test_charge_et_surcharge_avec_capacite(connexion, configuration) -> None:
    with connexion:
        depot.enregistrer_consommations(
            connexion, [ConsommationPoste(poste_id="P04", semaine=50, valeur_mw=14.0)]
        )
        depot.enregistrer_transits(
            connexion, [Transit(ligne_id="L02", horodatage=date("2026-12-10T10:00"), valeur_mw=-8)]
        )
    niveaux = {
        kv: niveau.model_copy(update={"capacite_mw": 20.0})
        for kv, niveau in configuration.reseau.niveaux_tension.items()
    }
    reseau = configuration.reseau.model_copy(update={"niveaux_tension": niveaux})
    avec_capacite = configuration.model_copy(update={"reseau": reseau})

    meilleure = chercher(connexion, avec_capacite, "P04", hors_service=["L02", "L03"])
    meilleure = meilleure.propositions[0]
    (etape,) = meilleure.etapes
    assert meilleure.charge_reprise_mw == 14.0
    assert (etape.transit_mw, etape.charge_estimee_mw) == (8.0, 22.0)  # 8 MW mesurés + 14 MW
    assert (etape.capacite_mw, etape.surcharge) == (20.0, "surcharge")
    assert meilleure.surcharges == ["L02"]


def test_surcharge_inconnue_sans_capacite(connexion, configuration) -> None:
    meilleure = chercher(connexion, configuration, "P04", hors_service=["L02", "L03"])
    assert [e.surcharge for e in meilleure.propositions[0].etapes] == ["inconnue"]


def test_le_nombre_de_propositions_est_borne(connexion, configuration) -> None:
    parametres = configuration.application.realimentation.model_copy(update={"propositions_max": 1})
    application = configuration.application.model_copy(update={"realimentation": parametres})
    limitee = configuration.model_copy(update={"application": application})
    assert len(chercher(connexion, limitee, "P04", hors_service=["L02", "L03"]).propositions) == 1


def test_poste_inconnu(connexion, configuration) -> None:
    with pytest.raises(ErreurSimulation, match="Poste inconnu"):
        chercher(connexion, configuration, "P99")


def test_sans_source_la_recherche_est_refusee(connexion, configuration) -> None:
    types = {
        nom: type_.model_copy(update={"est_source": False})
        for nom, type_ in configuration.reseau.types_postes.items()
    }
    # Reconstruit le réseau (``ids_sources`` est mis en cache sur l'instance d'origine).
    donnees = configuration.reseau.model_dump() | {"types_postes": types}
    reseau = ConfigReseau.model_validate(donnees)
    with pytest.raises(ErreurSimulation, match="source"):
        chercher(connexion, configuration.model_copy(update={"reseau": reseau}), "P04")


# --- API ----------------------------------------------------------------------------------


@pytest.fixture
def client(configuration: Configuration, monkeypatch: pytest.MonkeyPatch):
    with client_connecte(configuration, monkeypatch) as client:
        yield client


def test_api_realimentation(client: TestClient) -> None:
    corps = {
        "instant": "2026-12-10T10:00",
        "poste_id": "P04",
        "lignes_hors_service": ["L02", "L03"],
    }
    reponse = client.post("/api/realimentation", json=corps)
    assert reponse.status_code == 200
    donnees = reponse.json()
    assert donnees["statut"] == "chemin_trouve"
    assert donnees["propositions"][0]["lignes_a_fermer"] == ["L02"]


def test_api_poste_inconnu_est_refuse(client: TestClient) -> None:
    reponse = client.post("/api/realimentation", json={"poste_id": "P99"})
    assert reponse.status_code == 422
    assert "P99" in reponse.json()["detail"]


def test_api_exige_un_poste(client: TestClient) -> None:
    assert client.post("/api/realimentation", json={}).status_code == 422
