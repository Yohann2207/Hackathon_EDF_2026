"""Route « planification » : meilleur créneau pour des travaux, au sens du risque N-1."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.dependances import ConfigurationDep, ConnexionDep, MaintenantDep
from backend.app.models.api import ErreurDetaillee, RequetePlanification
from backend.app.models.domaine import PlanTravaux
from backend.app.services.planification import planifier

routeur = APIRouter(tags=["planification"])


@routeur.post(
    "/planification",
    summary="Proposer le meilleur créneau pour des travaux",
    responses={422: {"model": ErreurDetaillee, "description": "Travaux ou fenêtre invalides."}},
)
def planification(
    requete: RequetePlanification,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
) -> PlanTravaux:
    """Classe les créneaux possibles pour consigner ``lignes`` pendant ``duree_jours`` jours.

    Chaque journée de la fenêtre est évaluée avec et sans les consignations ; le créneau
    recommandé (le premier) est celui qui ajoute le moins de risques (postes hors tension,
    risques N-1, secours insuffisants, lignes indisponibles) sur toute la durée. Les bornes
    (durée, largeur de fenêtre) sont dans ``application.yaml › planification``. Sans effet
    sur la base.
    """
    return planifier(
        connexion,
        configuration,
        maintenant,
        requete.lignes,
        requete.duree_jours,
        requete.debut,
        requete.fin,
    )
