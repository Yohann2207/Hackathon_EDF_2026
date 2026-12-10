"""Traduction des erreurs métier en réponses HTTP lisibles."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.app.api import codes_http
from backend.app.imports import ErreurImport
from backend.app.models.api import ErreurDetaillee
from backend.app.services.schema_poste import PosteInconnu
from backend.app.services.simulation import ErreurSimulation


def _reponse(code: int, detail: str, erreurs: list[str] | None = None) -> JSONResponse:
    corps = ErreurDetaillee(detail=detail, erreurs=erreurs or [])
    return JSONResponse(status_code=code, content=corps.model_dump())


async def _erreur_import(_: Request, erreur: ErreurImport) -> JSONResponse:
    return _reponse(codes_http.DONNEES_INVALIDES, erreur.message, erreur.details)


async def _erreur_simulation(_: Request, erreur: ErreurSimulation) -> JSONResponse:
    return _reponse(codes_http.DONNEES_INVALIDES, str(erreur))


async def _poste_inconnu(_: Request, erreur: PosteInconnu) -> JSONResponse:
    return _reponse(codes_http.INTROUVABLE, f"Poste inconnu : {erreur.args[0]}")


def enregistrer_gestionnaires(application: FastAPI) -> None:
    """Associe chaque erreur métier à sa réponse HTTP."""
    gestionnaires = {
        ErreurImport: _erreur_import,
        ErreurSimulation: _erreur_simulation,
        PosteInconnu: _poste_inconnu,
    }
    for erreur, gestionnaire in gestionnaires.items():
        application.add_exception_handler(erreur, gestionnaire)  # type: ignore[arg-type]
