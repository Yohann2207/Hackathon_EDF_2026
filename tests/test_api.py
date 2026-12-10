"""Tests de l'API REST (de bout en bout, avec une base de test).

Nécessitent ``httpx`` (client de test de FastAPI) : ``pip install -r requirements-dev.txt``.
Sans lui, ces tests sont ignorés.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402  (après le contrôle de httpx)

from backend.app.main import creer_application  # noqa: E402
from backend.app.models.config import Configuration  # noqa: E402

EN_TETE_TRAVAUX = "reference;ouvrage;date_debut;date_fin;regime;libelle\n"


@pytest.fixture
def client(configuration: Configuration) -> Iterator[TestClient]:
    """Client HTTP sur une application neuve (base de test vide, créée au démarrage)."""
    with TestClient(creer_application(configuration)) as client:
        yield client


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
