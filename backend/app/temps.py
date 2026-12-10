"""Gestion du temps : convention « heure locale sans fuseau » et horloge de l'application.

Convention : toutes les dates manipulées par l'application sont des ``datetime``
naïfs (sans fuseau) exprimés en heure locale du fuseau configuré dans
``config/application.yaml``. C'est aussi le format des fichiers importés et du
sélecteur de date du navigateur. Une date reçue avec un fuseau explicite
(ex. ``2026-12-10T08:00Z``) est convertie dans cette convention.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from backend.app.models.config import ParametresTemps


def vers_heure_locale(instant: datetime, fuseau: str) -> datetime:
    """Convertit un instant en heure locale sans fuseau, à la seconde près."""
    if instant.tzinfo is not None:
        instant = instant.astimezone(ZoneInfo(fuseau)).replace(tzinfo=None)
    return instant.replace(microsecond=0)


def instant_present(parametres: ParametresTemps) -> datetime:
    """Instant « maintenant » de l'application : horloge figée si configurée, sinon réelle."""
    if parametres.maintenant_fige is not None:
        return parametres.maintenant_fige
    return datetime.now(ZoneInfo(parametres.fuseau_horaire)).replace(tzinfo=None, microsecond=0)


def bornes_du_jour(jour: date) -> tuple[datetime, datetime]:
    """Début (00:00) du jour et début du jour suivant."""
    debut = datetime.combine(jour, time.min)
    return debut, debut + timedelta(days=1)
