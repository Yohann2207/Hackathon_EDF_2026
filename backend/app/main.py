"""Point d'entrée de l'application FastAPI.

Lancement en développement (depuis la racine du dépôt) ::

    uvicorn backend.app.main:app --reload

* API : http://localhost:8000/api/… — documentation interactive : http://localhost:8000/api/docs
* Front compilé (``npm run build``) servi à la racine http://localhost:8000/ s'il existe.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app import __version__
from backend.app.api import (
    routes_auth,
    routes_etat,
    routes_export,
    routes_import,
    routes_opendata,
    routes_planification,
    routes_realimentation,
    routes_reseau,
    routes_scenarios,
    routes_secours,
    routes_simulation,
    routes_systeme,
)
from backend.app.api.authentification import verifier_configuration_authentification
from backend.app.api.erreurs import enregistrer_gestionnaires
from backend.app.api.securite import ajouter_entetes_securite
from backend.app.chemins import RACINE_DEPOT
from backend.app.config_loader import VARIABLE_DOSSIER_CONFIG, charger_configuration
from backend.app.db.connexion import initialiser_base
from backend.app.models.config import Configuration

journal = logging.getLogger(__name__)

#: Modules de routes, tous montés sous le préfixe /api.
MODULES_ROUTES = (
    routes_auth,
    routes_systeme,
    routes_reseau,
    routes_etat,
    routes_simulation,
    routes_scenarios,
    routes_planification,
    routes_realimentation,
    routes_secours,
    routes_opendata,
    routes_import,
    routes_export,
)


def creer_application(configuration: Configuration | None = None) -> FastAPI:
    """Construit l'application (une configuration peut être fournie, par exemple en test)."""
    if configuration is None:
        reference = RACINE_DEPOT / "prive" / "reference_edf"
        dossier = None
        if not os.environ.get(VARIABLE_DOSSIER_CONFIG) and (reference / "htb.sqlite").is_file():
            dossier = reference / "config"
        configuration = charger_configuration(dossier)

    @asynccontextmanager
    async def cycle_de_vie(_: FastAPI) -> AsyncIterator[None]:
        verifier_configuration_authentification()
        # Au démarrage : schéma créé si besoin et topologie de reseau.yaml recopiée en base.
        initialiser_base(configuration.application.base_de_donnees.chemin, configuration.reseau)
        yield

    application = FastAPI(
        title=configuration.application.nom,
        version=__version__,
        description="API du prototype de visualisation du réseau HTB.",
        lifespan=cycle_de_vie,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    application.state.configuration = configuration

    application.add_middleware(
        CORSMiddleware,
        allow_origins=configuration.application.api.origines_cors,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Jeton-Import"],
        allow_credentials=True,
    )
    application.middleware("http")(ajouter_entetes_securite)
    enregistrer_gestionnaires(application)
    for module in MODULES_ROUTES:
        application.include_router(module.routeur, prefix="/api")

    servir_front(application, configuration.application.front.dossier_dist)
    return application


def servir_front(application: FastAPI, dossier: Path) -> None:
    """Sert le front compilé à la racine du site, s'il a été construit."""
    if (dossier / "index.html").is_file():
        application.mount("/", StaticFiles(directory=dossier, html=True), name="front")
    else:
        journal.info("Front non compilé (%s absent) : seule l'API est servie.", dossier)


app = creer_application()
