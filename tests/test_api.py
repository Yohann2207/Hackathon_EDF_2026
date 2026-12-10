"""Tests de l'API REST (de bout en bout, avec une base de test).

Nécessitent ``httpx`` (client de test de FastAPI) : ``pip install -r requirements-dev.txt``.
Sans lui, ces tests sont ignorés.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC

import pytest

pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from backend.app.db import depot
from backend.app.main import creer_application
from backend.app.models.config import Configuration, PlageReference
from backend.app.models.domaine import ConsommationPoste, Source, Transit
from tests.outils import MAINTENANT, date, periode

EN_TETE_TRAVAUX = "reference;ouvrage;date_debut;date_fin;regime;libelle\n"


@contextmanager
def client_connecte(
    configuration: Configuration, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """Client HTTP authentifié sur une application neuve créée à partir de la configuration."""
    monkeypatch.setenv("HTB_LOGIN_USERNAME", "user")
    monkeypatch.setenv("HTB_LOGIN_PASSWORD", "1234")
    monkeypatch.setenv("HTB_SESSION_SECRET", "secret-de-session-de-test-32-octets")
    with TestClient(creer_application(configuration)) as client:
        connexion = client.post(
            "/api/auth/login",
            json={"username": "user", "mot_de_passe": "1234"},
        )
        assert connexion.status_code == 200
        yield client


@pytest.fixture
def client(configuration: Configuration, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Client HTTP sur une application neuve (base de test vide, créée au démarrage)."""
    with client_connecte(configuration, monkeypatch) as client:
        yield client


def test_authentification_protege_l_api(client: TestClient) -> None:
    client.cookies.clear()
    assert client.get("/api/auth/session").json() == {"authentifie": False}
    assert client.get("/api/config").status_code == 401
    assert client.get("/api/docs").status_code == 401
    assert client.get("/api/sante").status_code == 200
    prevol = client.options(
        "/api/config",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert prevol.status_code == 200
    assert prevol.headers["access-control-allow-origin"] == "http://localhost:5173"

    client.cookies.set("htb_session", "9999999999." + "0" * 64)
    assert client.get("/api/auth/session").json() == {"authentifie": False}
    assert client.get("/api/config").status_code == 401
    client.cookies.clear()

    mauvais_identifiants = client.post(
        "/api/auth/login", json={"username": "user", "mot_de_passe": "incorrect"}
    )
    assert mauvais_identifiants.status_code == 401
    assert client.get("/api/config").status_code == 401

    connexion = client.post(
        "/api/auth/login",
        json={"username": "USER", "mot_de_passe": "1234"},
    )
    assert connexion.status_code == 200
    assert "httponly" in connexion.headers["set-cookie"].lower()
    assert client.get("/api/config").status_code == 200

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/config").status_code == 401


def importer_travaux(client: TestClient, *lignes: str, **entetes: str):
    contenu = (EN_TETE_TRAVAUX + "\n".join(lignes) + "\n").encode()
    return client.post(
        "/api/import/travaux",
        files={"fichier": ("programme.csv", contenu, "text/csv")},
        headers=entetes,
    )


def test_sante_et_entetes_de_securite(client: TestClient) -> None:
    reponse = client.get("/api/sante")
    assert reponse.status_code == 200
    assert reponse.json()["statut"] == "ok"
    assert reponse.headers["X-Content-Type-Options"] == "nosniff"
    assert reponse.headers["X-Frame-Options"] == "DENY"


def test_config_publique(client: TestClient) -> None:
    config = client.get("/api/config").json()
    assert config["etat_par_defaut"] == "sous_tension"
    assert [c["id"] for c in config["couches"]][:2] == ["lignes", "postes"]


def test_copie_hors_connexion_protegee_et_fidele_aux_donnees(
    configuration: Configuration, connexion: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    application = configuration.application
    temps = application.temps.model_copy(
        update={
            "maintenant_fige": MAINTENANT,
            "couverture_reference": {
                "historique": [PlageReference(debut=date("2025-01-01"), fin=date("2026-01-01"))],
                "previsionnel": [PlageReference(debut=date("2027-01-01"), fin=date("2028-01-01"))],
            },
        }
    )
    configuration = configuration.model_copy(
        update={"application": application.model_copy(update={"temps": temps})}
    )
    horodatage = date("2025-06-02T09:00")
    with connexion:
        depot.enregistrer_periodes(
            connexion,
            [periode("L02", "2025-06-02T08:00", "2025-06-03T08:00")],
            importe_le=MAINTENANT,
        )
        depot.enregistrer_transits(
            connexion, [Transit(ligne_id="L01", horodatage=horodatage, valeur_mw=-12.3)]
        )
        depot.enregistrer_consommations(
            connexion, [ConsommationPoste(poste_id="P01", semaine=23, valeur_mw=12.34)]
        )
    with client_connecte(configuration, monkeypatch) as client:
        reponse = client.get("/api/hors-connexion")
        assert reponse.status_code == 200
        assert reponse.headers["cache-control"] == "no-store"
        copie = reponse.json()
        assert copie["reseau"] == client.get("/api/reseau").json()
        assert copie["debut"] == "2025-01-01T00:00:00"
        assert copie["fin"] == "2028-01-01T00:00:00"
        assert copie["transits"] == {
            "L01": {
                "secondes": [int(horodatage.replace(tzinfo=UTC).timestamp())],
                "puissances_mw": [-12.3],
            }
        }
        assert copie["visualisation"]["consommations"] == [
            {"poste_id": "P01", "semaine": 23, "valeur_mw": 12.34}
        ]
        assert len(copie["evenements"]) == 1
        assert copie["schemas"]["P01"]["poste"]["id"] == "P01"

        for instant in (
            "2025-06-02T07:00:00",
            "2025-06-02T10:00:00",
            "2025-06-03T08:00:00",
            "2026-08-03T08:00:00",
            "2027-01-01T00:00:00",
        ):
            situation = next(s for s in reversed(copie["situations"]) if s["instant"] <= instant)
            assert {**situation, "instant": instant} == client.get(
                "/api/etat", params={"t": instant}
            ).json()

        client.cookies.clear()
        reponse = client.get("/api/hors-connexion")
        assert reponse.status_code == 401
        assert reponse.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("reference_edf", "categorie_historique"),
    [(False, "consignation"), (True, "indisponibilite")],
)
def test_visualisation_restitue_le_profil_et_le_motif_des_evenements(
    configuration: Configuration,
    connexion: sqlite3.Connection,
    reference_edf: bool,
    categorie_historique: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    application = configuration.application
    couverture = {
        "historique": [PlageReference(debut=date("2025-01-01"), fin=date("2026-01-01"))],
        "previsionnel": [PlageReference(debut=date("2027-01-01"), fin=date("2028-01-01"))],
    }
    temps = application.temps.model_copy(
        update={
            "maintenant_fige": MAINTENANT,
            "couverture_reference": couverture if reference_edf else None,
        }
    )
    configuration = configuration.model_copy(
        update={"application": application.model_copy(update={"temps": temps})}
    )
    with connexion:
        depot.enregistrer_consommations(
            connexion, [ConsommationPoste(poste_id="P01", semaine=1, valeur_mw=12.34)]
        )
        depot.enregistrer_periodes(
            connexion,
            [
                periode("L01", "2025-12-30", "2025-12-31"),
                periode("L02", "2025-12-31T20:00", "2026-01-01T04:00"),
                periode("L02", "2025-12-31T23:00", "2026-01-01T01:00", etat="sous_tension"),
                periode("L03", "2026-12-01", "2026-12-02", etat="special"),
                periode("L04", "2027-01-01", "2027-01-02", source=Source.PREVISIONNEL),
            ],
            importe_le=MAINTENANT,
        )
    with client_connecte(configuration, monkeypatch) as client:
        reponse = client.get(
            "/api/visualisation", params={"debut": "2025-12-31T22:00", "fin": "2027-01-01T10:00"}
        )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["consommations"] == [{"poste_id": "P01", "semaine": 1, "valeur_mw": 12.34}]
    assert [(e["ligne_id"], e["categorie"]) for e in corps["evenements"]] == [
        ("L02", categorie_historique),
        ("L03", "etat_special"),
        ("L04", "consignation"),
    ]
    plages = [(p["ligne_id"], p["debut"], p["fin"]) for p in corps["plages_hors_service"]]
    assert plages[:1] == [("L02", "2025-12-31T22:00:00", "2025-12-31T23:00:00")]
    assert plages[-1:] == [("L04", "2027-01-01T00:00:00", "2027-01-01T10:00:00")]
    assert plages[1:-1] == (
        [] if reference_edf else [("L02", "2026-01-01T01:00:00", "2026-01-01T04:00:00")]
    )


def test_reseau_avec_traces(client: TestClient) -> None:
    reseau = client.get("/api/reseau").json()
    assert len(reseau["postes"]) == 12
    assert all(len(ligne["trace"]) >= 2 for ligne in reseau["lignes"])


def test_etat_apres_import_du_programme_de_travaux(client: TestClient) -> None:
    reponse = importer_travaux(client, "T1;L02;15/12/2030 08:00;15/12/2030 17:00;CONSIGNATION;x")
    assert reponse.status_code == 200
    assert reponse.json()["nb_enregistrements"] == 1

    etat = client.get("/api/etat", params={"t": "2030-12-15T10:00"}).json()
    assert etat["temporalite"] == "previsionnel"
    assert {c["id"] for c in etat["contraintes"]} == {"R01-1", "TOPO-ANT-P04"}


def test_un_import_invalide_renvoie_toutes_les_erreurs(client: TestClient) -> None:
    reponse = importer_travaux(client, "T1;L99;15/12/2030 08:00;;CONSIGNATION;x")
    assert reponse.status_code == 422
    assert reponse.json()["erreurs"] == ["ligne 2 : ligne inconnue 'L99'"]


def test_une_extension_non_autorisee_est_refusee(client: TestClient) -> None:
    reponse = client.post(
        "/api/import/travaux", files={"fichier": ("programme.exe", b"MZ", "text/plain")}
    )
    assert reponse.status_code == 415


def test_le_jeton_est_exige_s_il_est_configure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTB_JETON_IMPORT", "secret")
    ligne = "T1;L02;15/12/2030 08:00;;CONSIGNATION;x"
    assert importer_travaux(client, ligne).status_code == 401
    assert importer_travaux(client, ligne, **{"X-Jeton-Import": "secret"}).status_code == 200


def test_simulation(client: TestClient) -> None:
    corps = {"instant": "2030-01-01T10:00", "lignes_hors_service": ["L02", "L03"]}
    etat = client.post("/api/simulation", json=corps).json()
    assert etat["simulation"] is True
    assert "TOPO-HT-P04" in {c["id"] for c in etat["contraintes"]}


def test_simulation_avec_ouvrages_ajoutes(client: TestClient) -> None:
    assert client.get("/api/reseau").json()["emplacements"] == []
    corps = {
        "instant": "2030-01-01T10:00",
        "lignes_hors_service": ["L12"],
        "lignes_ajoutees": [{"id": "N-L1", "poste_a": "P04", "poste_b": "P11"}],
    }
    reponse = client.post("/api/simulation", json=corps)
    assert reponse.status_code == 200
    assert "N-L1" in {e["ligne_id"] for e in reponse.json()["lignes"]}


def test_simulation_qui_isole_une_source(client: TestClient) -> None:
    reponse = client.post("/api/simulation", json={"lignes_hors_service": ["L12"]})
    assert reponse.status_code == 422
    assert "MARIN" in reponse.json()["detail"]


def test_liaisons_de_secours(client: TestClient) -> None:
    liaisons = client.get("/api/secours", params={"annee": 2026}).json()
    assert {liaison["poste_id"] for liaison in liaisons} >= {"P01", "P03"}
    evaluation = client.get("/api/secours/P03", params={"t": "2030-01-01T10:00"}).json()
    assert evaluation["liaison_id"] == "SEC-P03"
    assert evaluation["alimente"] is True and evaluation["secours_necessaire"] is False
    assert client.get("/api/secours/P99").status_code == 404


def test_sauvegarder_comparer_et_supprimer_une_simulation(client: TestClient) -> None:
    corps = {
        "nom": "Coupure de LEVANTE - SIROCCO",
        "instant": "2030-01-01T10:00",
        "scenario": {"lignes_hors_service": ["L02", "L03"]},
    }
    cree = client.post("/api/scenarios", json=corps)
    assert cree.status_code == 201
    scenario = cree.json()
    assert scenario["nom"] == corps["nom"]
    assert [s["id"] for s in client.get("/api/scenarios").json()] == [scenario["id"]]

    etat = client.get(f"/api/scenarios/{scenario['id']}/etat").json()
    assert etat["simulation"] is True
    assert "TOPO-HT-P04" in {c["id"] for c in etat["contraintes"]}

    comparaison = client.get(
        f"/api/scenarios/{scenario['id']}/comparaison", params={"t": "2030-01-01T10:00"}
    ).json()
    assert comparaison["scenario"]["id"] == scenario["id"]
    assert {c["ligne_id"] for c in comparaison["diff"]["changements"]} == {"L02", "L03"}
    assert "TOPO-HT-P04" in {c["id"] for c in comparaison["diff"]["contraintes_apparues"]}

    assert client.delete(f"/api/scenarios/{scenario['id']}").status_code == 204
    assert client.get("/api/scenarios").json() == []
    assert client.delete(f"/api/scenarios/{scenario['id']}").status_code == 404
    assert client.get(f"/api/scenarios/{scenario['id']}/etat").status_code == 404


def test_une_simulation_invalide_n_est_pas_sauvegardee(client: TestClient) -> None:
    # Couper la seule ligne de MARIN isolerait une source : refus, rien n'est enregistré.
    corps = {
        "nom": "Isolement",
        "instant": "2030-01-01T10:00",
        "scenario": {"lignes_hors_service": ["L12"]},
    }
    reponse = client.post("/api/scenarios", json=corps)
    assert reponse.status_code == 422
    assert "MARIN" in reponse.json()["detail"]
    assert client.get("/api/scenarios").json() == []
    assert client.post("/api/scenarios", json={**corps, "nom": ""}).status_code == 422


def test_simulation_incoherente(client: TestClient) -> None:
    reponse = client.post("/api/simulation", json={"lignes_hors_service": ["L99"]})
    assert reponse.status_code == 422
    assert "L99" in reponse.json()["detail"]


def test_diff_et_schema_de_poste(client: TestClient) -> None:
    importer_travaux(client, "T1;L11;15/12/2030 08:00;15/12/2030 17:00;CONSIGNATION;x")
    diff = client.get(
        "/api/diff", params={"t1": "2030-12-15T07:00", "t2": "2030-12-15T09:00"}
    ).json()
    assert [c["ligne_id"] for c in diff["changements"]] == ["L11"]

    schema = client.get("/api/postes/P01/schema", params={"t": "2030-12-15T09:00"}).json()
    assert schema["departs"][0]["en_service"] is False
    assert client.get("/api/postes/P99/schema").status_code == 404


def test_un_intervalle_trop_long_est_refuse(client: TestClient) -> None:
    reponse = client.get(
        "/api/contraintes/fenetres", params={"debut": "2030-01-01T00:00", "fin": "2030-06-01T00:00"}
    )
    assert reponse.status_code == 422


def test_export_word_de_comparaison(client: TestClient) -> None:
    reponse = client.get(
        "/api/export/comparaison", params={"t1": "2026-12-10T10:00", "t2": "2026-12-11T10:00"}
    )
    assert reponse.status_code == 200
    assert reponse.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert (
        "comparaison_2026-12-10_10h00_2026-12-11_10h00.docx"
        in reponse.headers["content-disposition"]
    )
    assert reponse.content.startswith(b"PK")  # un .docx est une archive zip
    assert (
        client.get("/api/export/comparaison", params={"t1": "2026-12-10T10:00"}).status_code == 422
    )
