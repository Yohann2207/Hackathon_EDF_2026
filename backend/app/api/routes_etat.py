"""Routes « état du réseau » : situation à un instant, comparaison, transits, chronologie."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.dependances import (
    ConfigurationDep,
    ConnexionDep,
    InstantQuery,
    MaintenantDep,
    normaliser,
    verifier_intervalle,
)
from backend.app.models.api import DonneesVisualisation
from backend.app.models.domaine import (
    DiffReseau,
    EtatReseau,
    FenetreContrainte,
    PeriodeEtat,
    TransitsReseau,
)
from backend.app.services.chronologie import evenements_entre, fenetres_contraintes
from backend.app.services.diff import diff
from backend.app.services.etat import etat_reseau_a
from backend.app.services.transits import transits_a
from backend.app.services.visualisation import donnees_visualisation

routeur = APIRouter(tags=["état du réseau"])

#: Durées maximales des intervalles demandés (garde-fous contre les requêtes coûteuses).
DUREE_MAX_EVENEMENTS = timedelta(days=400)
DUREE_MAX_FENETRES = timedelta(days=31)
DUREE_MAX_VISUALISATION = timedelta(days=366 * 5)

DateQuery = Annotated[datetime, Query(description="Date ISO 8601 (heure locale si sans fuseau).")]
DateOptionnelleQuery = Annotated[
    datetime | None, Query(description="Date ISO 8601 (heure locale si sans fuseau).")
]


@routeur.get("/etat", summary="État du réseau à un instant")
def etat(
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    t: InstantQuery = None,
) -> EtatReseau:
    """État de chaque ligne, contraintes actives et lignes critiques (risques N-1).

    Avant « maintenant » l'historique fait foi, après lui le programme prévisionnel.
    """
    instant = normaliser(t, configuration, maintenant)
    return etat_reseau_a(connexion, configuration, instant, maintenant)


@routeur.get("/diff", summary="Différences entre deux instants")
def comparaison(
    t1: DateQuery,
    t2: DateQuery,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
) -> DiffReseau:
    """Lignes qui changent d'état et contraintes qui apparaissent ou disparaissent."""
    debut = normaliser(t1, configuration, maintenant)
    fin = normaliser(t2, configuration, maintenant)
    return diff(connexion, configuration, debut, fin, maintenant)


@routeur.get("/transits", summary="Transits mesurés à un instant")
def transits(
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    t: InstantQuery = None,
) -> TransitsReseau:
    """Dernière mesure récente de chaque ligne (en MW, positive de poste_a vers poste_b)."""
    return transits_a(connexion, configuration, normaliser(t, configuration, maintenant))


@routeur.get("/evenements", summary="Travaux et états spéciaux sur un intervalle")
def evenements(
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    debut: DateOptionnelleQuery = None,
    fin: DateOptionnelleQuery = None,
) -> list[PeriodeEtat]:
    """Périodes hors état normal qui font foi sur l'intervalle (par défaut : de
    maintenant - 30 jours à maintenant + 60 jours). Sert aux repères de la frise temporelle."""
    debut_effectif = normaliser(debut, configuration, maintenant - timedelta(days=30))
    fin_effective = normaliser(fin, configuration, maintenant + timedelta(days=60))
    verifier_intervalle(debut_effectif, fin_effective, DUREE_MAX_EVENEMENTS)
    return evenements_entre(connexion, configuration, debut_effectif, fin_effective, maintenant)


@routeur.get("/contraintes/fenetres", summary="Contraintes actives sur un intervalle")
def fenetres(
    debut: DateQuery,
    fin: DateQuery,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
) -> list[FenetreContrainte]:
    """Chaque contrainte apparue pendant l'intervalle, avec ses heures de début et de fin."""
    debut_effectif = normaliser(debut, configuration, maintenant)
    fin_effective = normaliser(fin, configuration, maintenant)
    verifier_intervalle(debut_effectif, fin_effective, DUREE_MAX_FENETRES)
    return fenetres_contraintes(connexion, configuration, debut_effectif, fin_effective, maintenant)


@routeur.get("/visualisation", summary="Consommations de référence et événements")
def visualisation(
    debut: DateQuery,
    fin: DateQuery,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
) -> DonneesVisualisation:
    """Consommations hebdomadaires et événements qui chevauchent la période demandée."""
    debut_effectif = normaliser(debut, configuration, maintenant)
    fin_effective = normaliser(fin, configuration, maintenant)
    verifier_intervalle(debut_effectif, fin_effective, DUREE_MAX_VISUALISATION)
    return donnees_visualisation(
        connexion, configuration, debut_effectif, fin_effective, maintenant
    )
