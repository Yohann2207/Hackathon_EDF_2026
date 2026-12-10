"""Transits sur les lignes (données issues d'une base séparée, importées à part)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from backend.app.db import depot
from backend.app.models.config import Configuration
from backend.app.models.domaine import TransitsReseau


def transits_a(
    connexion: sqlite3.Connection, configuration: Configuration, instant: datetime
) -> TransitsReseau:
    """Dernière mesure de chaque ligne, si elle date de moins de ``validite_minutes``.

    Une ligne sans mesure récente (instant futur, trou dans les données) est absente
    du résultat : le front affiche alors « transit inconnu » plutôt qu'une valeur périmée.
    """
    validite = timedelta(minutes=configuration.application.transits.validite_minutes)
    transits = depot.lire_transits_a(connexion, instant, validite)
    return TransitsReseau(instant=instant, transits=transits)
