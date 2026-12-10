"""Fixtures partagées par les tests.

Les tests utilisent la vraie configuration du dépôt (ce qui la valide au passage)
et une base SQLite temporaire, recréée pour chaque test.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from backend.app.config_loader import charger_configuration
from backend.app.db.connexion import creer_schema, ouvrir_connexion, synchroniser_referentiel
from backend.app.models.config import Configuration


@pytest.fixture(scope="session")
def configuration_depot() -> Configuration:
    """Configuration réelle du dépôt (dossier config/)."""
    return charger_configuration()


@pytest.fixture
def configuration(configuration_depot: Configuration, tmp_path: Path) -> Configuration:
    """Configuration du dépôt, avec une base SQLite propre au test."""
    application = configuration_depot.application
    base = application.base_de_donnees.model_copy(update={"chemin": tmp_path / "test.sqlite"})
    return configuration_depot.model_copy(
        update={"application": application.model_copy(update={"base_de_donnees": base})}
    )


@pytest.fixture
def connexion(configuration: Configuration) -> Iterator[sqlite3.Connection]:
    """Connexion à une base vide (schéma créé, référentiel synchronisé)."""
    connexion = ouvrir_connexion(configuration.application.base_de_donnees.chemin)
    creer_schema(connexion)
    synchroniser_referentiel(connexion, configuration.reseau)
    yield connexion
    connexion.close()
