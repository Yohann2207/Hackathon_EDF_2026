"""Dépendances FastAPI partagées par les routes : configuration, connexion, horloge, instants.

Utilisation dans une route ::

    @routeur.get("/exemple")
    def exemple(configuration: ConfigurationDep, connexion: ConnexionDep) -> ...:
        ...
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request

from backend.app.api import codes_http
from backend.app.db.connexion import ouvrir_connexion
from backend.app.models.config import Configuration
from backend.app.temps import instant_present, vers_heure_locale


def obtenir_configuration(requete: Request) -> Configuration:
    """Configuration chargée au démarrage de l'application."""
    return requete.app.state.configuration


ConfigurationDep = Annotated[Configuration, Depends(obtenir_configuration)]


def obtenir_connexion(configuration: ConfigurationDep) -> Iterator[sqlite3.Connection]:
    """Connexion SQLite propre à la requête, fermée à la fin de celle-ci."""
    connexion = ouvrir_connexion(configuration.application.base_de_donnees.chemin)
    try:
        yield connexion
    finally:
        connexion.close()


ConnexionDep = Annotated[sqlite3.Connection, Depends(obtenir_connexion)]


def obtenir_maintenant(configuration: ConfigurationDep) -> datetime:
    """Instant « maintenant » (horloge réelle, ou figée par la configuration)."""
    return instant_present(configuration.application.temps)


MaintenantDep = Annotated[datetime, Depends(obtenir_maintenant)]


def normaliser(
    instant: datetime | None, configuration: Configuration, defaut: datetime
) -> datetime:
    """Instant reçu converti en heure locale sans fuseau, ou valeur par défaut."""
    if instant is None:
        return defaut
    return vers_heure_locale(instant, configuration.application.temps.fuseau_horaire)


def verifier_intervalle(debut: datetime, fin: datetime, duree_max: timedelta) -> None:
    """Refuse un intervalle vide ou trop long (protection contre les requêtes coûteuses)."""
    if fin <= debut:
        raise HTTPException(codes_http.DONNEES_INVALIDES, "La fin doit suivre le début.")
    if fin - debut > duree_max:
        raise HTTPException(
            codes_http.DONNEES_INVALIDES,
            f"Intervalle trop long (maximum : {duree_max.days} jours).",
        )


#: Paramètre de requête « instant observé », commun à plusieurs routes.
InstantQuery = Annotated[
    datetime | None,
    Query(
        description="Instant observé, ISO 8601 (ex. 2026-12-10T14:00). Heure locale si aucun "
        "fuseau n'est indiqué. Par défaut : maintenant.",
    ),
]
