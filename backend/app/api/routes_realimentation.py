"""Route « réalimentation » : chemin pour remettre sous tension un poste hors tension."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.dependances import ConfigurationDep, ConnexionDep, MaintenantDep, normaliser
from backend.app.models.api import ErreurDetaillee, RequeteRealimentation
from backend.app.models.domaine import Realimentation
from backend.app.services.realimentation import proposer_realimentation

routeur = APIRouter(tags=["realimentation"])


@routeur.post(
    "/realimentation",
    summary="Chercher automatiquement un chemin de réalimentation pour un poste",
    responses={422: {"model": ErreurDetaillee, "description": "Poste ou scénario invalide."}},
)
def realimentation(
    requete: RequeteRealimentation,
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
) -> Realimentation:
    """Propositions classées (la première est recommandée) pour réalimenter ``poste_id``.

    Chaque proposition donne le chemin, les lignes à fermer, le nombre de manœuvres, les
    contraintes à respecter et les éventuelles surcharges. La situation de départ est la
    situation réelle à l'instant, modifiée par le scénario de simulation joint à la requête
    (mêmes champs que ``POST /api/simulation``). Rien n'est enregistré.
    """
    instant = normaliser(requete.instant, configuration, maintenant)
    return proposer_realimentation(
        connexion,
        configuration,
        instant,
        maintenant,
        requete.poste_id,
        hors_service=requete.lignes_hors_service,
        en_service=requete.lignes_en_service,
        lignes_sinistrees=requete.lignes_sinistrees,
        postes_ajoutes=requete.postes_ajoutes,
        lignes_ajoutees=requete.lignes_ajoutees,
    )
