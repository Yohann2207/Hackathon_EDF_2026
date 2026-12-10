"""Routes « scénarios » : simulations sauvegardées, à comparer ensuite à la situation réelle.

Un scénario est validé avant d'être enregistré : il doit pouvoir être simulé à son instant
(lignes connues, aucune source isolée…). Sa situation est recalculée à chaque lecture, donc
toujours cohérente avec les données importées.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from backend.app.api import codes_http
from backend.app.api.dependances import (
    ConfigurationDep,
    ConnexionDep,
    InstantQuery,
    MaintenantDep,
    normaliser,
)
from backend.app.db import depot
from backend.app.models.api import (
    ComparaisonScenario,
    ErreurDetaillee,
    RequeteScenario,
    ScenarioSauvegarde,
)
from backend.app.models.config import Configuration
from backend.app.models.domaine import EtatReseau
from backend.app.services.diff import comparer
from backend.app.services.etat import etat_reseau_a
from backend.app.services.simulation import simuler

routeur = APIRouter(tags=["scénarios"])

IdentifiantScenario = Annotated[int, Path(ge=1, description="Identifiant du scénario.")]


def _simuler_scenario(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    maintenant: datetime,
    instant: datetime,
    scenario: ScenarioSauvegarde | RequeteScenario,
) -> EtatReseau:
    contenu = scenario.scenario
    return simuler(
        connexion,
        configuration,
        instant,
        maintenant,
        hors_service=contenu.lignes_hors_service,
        en_service=contenu.lignes_en_service,
        lignes_sinistrees=contenu.lignes_sinistrees,
        postes_ajoutes=contenu.postes_ajoutes,
        lignes_ajoutees=contenu.lignes_ajoutees,
    )


def _scenario_existant(connexion: sqlite3.Connection, scenario_id: int) -> ScenarioSauvegarde:
    scenario = depot.lire_scenario(connexion, scenario_id)
    if scenario is None:
        raise HTTPException(codes_http.INTROUVABLE, f"Scénario inconnu : {scenario_id}")
    return scenario


@routeur.get("/scenarios", summary="Simulations sauvegardées")
def lister(connexion: ConnexionDep) -> list[ScenarioSauvegarde]:
    """Du plus récent au plus ancien."""
    return depot.lire_scenarios(connexion)


@routeur.post(
    "/scenarios",
    status_code=codes_http.CREE,
    summary="Sauvegarder une simulation",
    responses={
        422: {"model": ErreurDetaillee, "description": "Scénario invalide ou trop de scénarios."}
    },
)
def sauvegarder(
    requete: RequeteScenario,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
) -> ScenarioSauvegarde:
    """Vérifie que le scénario se simule à son instant, puis l'enregistre."""
    if depot.compter_scenarios(connexion) >= configuration.application.api.scenarios_max:
        raise HTTPException(
            codes_http.DONNEES_INVALIDES,
            "Trop de simulations sauvegardées : supprimez-en avant d'en ajouter.",
        )
    instant = normaliser(requete.instant, configuration, maintenant)
    _simuler_scenario(connexion, configuration, maintenant, instant, requete)  # validation
    with connexion:
        return depot.enregistrer_scenario(
            connexion, requete.nom.strip(), instant, requete.scenario, cree_le=datetime.now()
        )


@routeur.get("/scenarios/{scenario_id}/etat", summary="Situation simulée d'un scénario sauvegardé")
def etat_du_scenario(
    scenario_id: IdentifiantScenario,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
) -> EtatReseau:
    """Situation recalculée à l'instant du scénario (même format que ``POST /api/simulation``)."""
    scenario = _scenario_existant(connexion, scenario_id)
    return _simuler_scenario(connexion, configuration, maintenant, scenario.instant, scenario)


@routeur.get(
    "/scenarios/{scenario_id}/comparaison",
    summary="Comparer la situation réelle à un instant et une simulation sauvegardée",
)
def comparaison(
    scenario_id: IdentifiantScenario,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    t: InstantQuery = None,
) -> ComparaisonScenario:
    """Situation simulée (à l'instant du scénario) et différences avec la situation réelle à
    ``t`` (par défaut : maintenant) : lignes qui changent, ouvrages ajoutés, contraintes."""
    scenario = _scenario_existant(connexion, scenario_id)
    simulee = _simuler_scenario(connexion, configuration, maintenant, scenario.instant, scenario)
    reelle = etat_reseau_a(
        connexion, configuration, normaliser(t, configuration, maintenant), maintenant
    )
    return ComparaisonScenario(scenario=scenario, etat=simulee, diff=comparer(reelle, simulee))


@routeur.delete(
    "/scenarios/{scenario_id}",
    status_code=codes_http.SANS_CONTENU,
    summary="Supprimer une simulation sauvegardée",
)
def supprimer(scenario_id: IdentifiantScenario, connexion: ConnexionDep) -> Response:
    with connexion:
        if not depot.supprimer_scenario(connexion, scenario_id):
            raise HTTPException(codes_http.INTROUVABLE, f"Scénario inconnu : {scenario_id}")
    return Response(status_code=codes_http.SANS_CONTENU)
