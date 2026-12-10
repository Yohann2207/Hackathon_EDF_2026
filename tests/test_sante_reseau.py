"""Paramètres de la jauge de santé du réseau (application.yaml › sante_reseau)."""

import pytest
from pydantic import ValidationError

from backend.app.models.config import ParametresSanteReseau
from tests.test_api import client_connecte


def test_valeurs_par_defaut_coherentes() -> None:
    parametres = ParametresSanteReseau()
    assert parametres.seuil_vigilance <= parametres.seuil_bon
    assert parametres.penalite_poste_hors_tension > parametres.penalite_risque_n1


def test_seuils_dans_le_mauvais_ordre_sont_refuses() -> None:
    with pytest.raises(ValidationError):
        ParametresSanteReseau(seuil_bon=40, seuil_vigilance=60)


def test_penalite_negative_refusee() -> None:
    with pytest.raises(ValidationError):
        ParametresSanteReseau(penalite_risque_n1=-1)


def test_la_config_publique_expose_la_jauge(configuration, monkeypatch) -> None:
    with client_connecte(configuration, monkeypatch) as client:
        sante = client.get("/api/config").json()["sante_reseau"]
    assert set(sante) == set(ParametresSanteReseau.model_fields)
