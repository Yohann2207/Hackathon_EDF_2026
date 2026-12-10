"""Routes « réseau » : topologie et sous-schémas des postes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path

from backend.app.api.codes_http import DONNEES_INVALIDES
from backend.app.api.dependances import (
    ConfigurationDep,
    ConnexionDep,
    InstantQuery,
    MaintenantDep,
    normaliser,
)
from backend.app.models.config import MOTIF_IDENTIFIANT
from backend.app.models.domaine import LigneTracee, Reseau, SchemaPoste
from backend.app.services.etat import etat_reseau_a
from backend.app.services.geometrie import tracer_lignes
from backend.app.services.schema_poste import construire_schema_poste

routeur = APIRouter(tags=["réseau"])


@routeur.get("/reseau", summary="Topologie : postes, lignes (avec leur tracé), transformateurs")
def reseau(configuration: ConfigurationDep) -> Reseau:
    """Topologie issue de config/reseau.yaml, avec le tracé calculé de chaque ligne."""
    config_reseau = configuration.reseau
    traces = tracer_lignes(config_reseau)
    return Reseau(
        nom=config_reseau.nom,
        postes=config_reseau.postes,
        lignes=[
            LigneTracee(**ligne.model_dump(), trace=traces[ligne.id])
            for ligne in config_reseau.lignes
        ],
        transformateurs=config_reseau.transformateurs,
        fond_carte=config_reseau.fond_carte,
        emplacements=config_reseau.emplacements,
    )


@routeur.get("/postes/{poste_id}/schema", summary="Sous-schéma d'un poste à un instant")
def schema_poste(
    poste_id: Annotated[str, Path(pattern=MOTIF_IDENTIFIANT, description="Identifiant du poste.")],
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    t: InstantQuery = None,
) -> SchemaPoste:
    """Jeux de barres, départs de lignes (avec leur état) et transformateurs du poste,
    avec une disposition prête à dessiner, et les contraintes qui le concernent."""
    instant = normaliser(t, configuration, maintenant)
    etat = etat_reseau_a(connexion, configuration, instant, maintenant)
    if etat.temporalite is None:
        raise HTTPException(DONNEES_INVALIDES, "Aucune donnée d'état à cet instant.")
    return construire_schema_poste(poste_id, configuration, etat)
