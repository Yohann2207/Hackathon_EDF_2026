"""Route « simulation » : consignations virtuelles et perte d'un second ouvrage."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.dependances import ConfigurationDep, ConnexionDep, MaintenantDep, normaliser
from backend.app.models.api import ErreurDetaillee, RequeteSimulation
from backend.app.models.domaine import EtatReseau
from backend.app.services.simulation import simuler

routeur = APIRouter(tags=["simulation"])


@routeur.post(
    "/simulation",
    summary="Simuler des coupures, remises en service et ajouts d'ouvrages",
    responses={422: {"model": ErreurDetaillee, "description": "Scénario incohérent."}},
)
def simulation(
    requete: RequeteSimulation,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
) -> EtatReseau:
    """Situation réelle à l'instant demandé, modifiée par le scénario, avec contraintes et
    risques N-1 recalculés. Rien n'est enregistré : la simulation est sans effet sur la base.

    Des postes peuvent être créés sur les emplacements fixes de reseau.yaml, et des lignes
    tirées entre deux postes. Une action qui isolerait une source est refusée (422).
    Pour simuler la perte d'un second ouvrage, citer les deux lignes dans
    ``lignes_hors_service``.
    """
    instant = normaliser(requete.instant, configuration, maintenant)
    return simuler(
        connexion,
        configuration,
        instant,
        maintenant,
        hors_service=requete.lignes_hors_service,
        en_service=requete.lignes_en_service,
        lignes_sinistrees=requete.lignes_sinistrees,
        postes_ajoutes=requete.postes_ajoutes,
        lignes_ajoutees=requete.lignes_ajoutees,
    )
