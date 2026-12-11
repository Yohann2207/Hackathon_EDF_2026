"""Routes « open data » : système électrique de l'île et couches issues d'EDF Corse."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from backend.app.api.codes_http import INTROUVABLE
from backend.app.api.dependances import (
    ConfigurationDep,
    ConnexionDep,
    InstantQuery,
    MaintenantDep,
    normaliser,
)
from backend.app.db import depot
from backend.app.models.api import ReseauHta
from backend.app.models.domaine import Carte3D, ProductionCommune, SystemeElectrique
from backend.app.services import opendata
from backend.app.services.carte3d import carte3d

routeur = APIRouter(tags=["open data"])


@routeur.get("/systeme", summary="Système électrique de l'île à un instant (open data EDF)")
def systeme(
    configuration: ConfigurationDep, maintenant: MaintenantDep, t: InstantQuery = None
) -> SystemeElectrique:
    """Production par filière (temps réel, mesure horaire ou profil de référence), signal
    eCorsicaWatt et bilan annuel (part renouvelable, émissions de CO2)."""
    instant = normaliser(t, configuration, maintenant)
    fuseau = configuration.application.temps.fuseau_horaire
    return opendata.systeme_electrique(instant, configuration.opendata, fuseau)


@routeur.get("/opendata/production-installee", summary="Puissance installée par commune")
def production_installee(configuration: ConfigurationDep) -> list[ProductionCommune]:
    """Registre des installations de production, agrégé par commune et par filière.
    Vide si le réseau n'a pas d'emplacements de communes (réseau de démonstration)."""
    return opendata.production_installee(configuration.reseau, configuration.opendata)


@routeur.get("/opendata/reseau-hta", summary="Réseau HTA (lignes aériennes et souterraines)")
def reseau_hta(configuration: ConfigurationDep) -> ReseauHta:
    """Tronçons HTA projetés sur le schéma, et leur style. Vide sans projection GPS."""
    return ReseauHta(
        styles=configuration.opendata.reseau_hta,
        traces=opendata.reseau_hta(configuration.reseau, configuration.opendata),
    )


@routeur.get("/carte3d", summary="Vue 3D : relief, postes et lignes avec le sens du courant")
def vue_3d(
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    t: InstantQuery = None,
    scenario: Annotated[
        int | None, Query(ge=1, description="Simulation sauvegardée à afficher (sinon : réel).")
    ] = None,
) -> Carte3D:
    """Relief de l'île (IGN, si le réseau est géolocalisé), postes avec leur puissance et
    lignes avec leur état et leur transit signé (positif de poste_a vers poste_b).
    Avec ``scenario``, la simulation sauvegardée est affichée à son propre instant."""
    sauvegarde = None
    if scenario is not None:
        sauvegarde = depot.lire_scenario(connexion, scenario)
        if sauvegarde is None:
            raise HTTPException(INTROUVABLE, f"Scénario inconnu : {scenario}")
    instant = normaliser(t, configuration, maintenant)
    return carte3d(connexion, configuration, instant, maintenant, sauvegarde)


@routeur.get("/opendata/orthophoto", summary="Photographie aérienne de l'île (vue 3D)")
def orthophoto(configuration: ConfigurationDep) -> FileResponse:
    """Orthophoto IGN (JPEG) drapée sur le relief de la vue 3D ; mise en cache par le navigateur."""
    chemin = configuration.opendata.fichiers.orthophoto
    if chemin is None or not chemin.is_file():
        raise HTTPException(
            INTROUVABLE, "Orthophoto absente (scripts/telecharger_relief_corse.py)."
        )
    return FileResponse(
        chemin, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"}
    )
