"""Routes « secours » : liaisons de secours (« sous-lignes ») et leur activation.

Destinées à l'interface comme à un calculateur externe : « si cette ligne saute, le poste
coupé peut-il être repris par son secours cette semaine ? ».
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query

from backend.app.api.codes_http import INTROUVABLE
from backend.app.api.dependances import (
    ConfigurationDep,
    ConnexionDep,
    InstantQuery,
    MaintenantDep,
    normaliser,
)
from backend.app.models.config import MOTIF_IDENTIFIANT
from backend.app.models.domaine import EvaluationSecours, LiaisonSecours
from backend.app.services.analyse_n1 import analyser_n1
from backend.app.services.etat import etats_lus_en_base, source_observee
from backend.app.services.secours import LiaisonInconnue, evaluer_secours, liaisons_secours

routeur = APIRouter(tags=["secours"])


@routeur.get("/secours", summary="Liaisons de secours et conditions d'activation par semaine")
def secours(
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    annee: Annotated[
        int | None,
        Query(ge=2000, le=2100, description="Année des saisons (défaut : année courante)."),
    ] = None,
) -> list[LiaisonSecours]:
    """Pour chaque poste : capacité de reprise hiver / été et, semaine par semaine,
    consommation, déficit éventuel et activabilité (le secours reprend toute la charge)."""
    return liaisons_secours(connexion, configuration, annee or maintenant.year)


@routeur.get("/secours/{poste_id}", summary="Activation du secours d'un poste à un instant")
def secours_du_poste(
    poste_id: Annotated[str, Path(pattern=MOTIF_IDENTIFIANT, description="Identifiant du poste.")],
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    t: InstantQuery = None,
) -> EvaluationSecours:
    """Semaine et saison de l'instant, bilan du secours, et indication que le poste est
    réellement hors tension dans la situation de cet instant (secours nécessaire)."""
    instant = normaliser(t, configuration, maintenant)
    hors_tension = None
    if source_observee(instant, maintenant, configuration) is not None:
        etats = etats_lus_en_base(connexion, configuration, instant, maintenant)
        analyse = analyser_n1({e.ligne_id: e for e in etats}, configuration.reseau)
        hors_tension = analyse.hors_tension if configuration.reseau.ids_sources else None
    try:
        return evaluer_secours(
            connexion, configuration, poste_id, instant, hors_tension=hors_tension
        )
    except LiaisonInconnue as erreur:
        raise HTTPException(INTROUVABLE, f"Poste inconnu : {poste_id}") from erreur
