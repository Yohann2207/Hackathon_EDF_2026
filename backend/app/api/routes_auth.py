"""Routes de connexion et de session."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.app.api import codes_http
from backend.app.api.authentification import (
    DUREE_SESSION_SECONDES,
    NOM_COOKIE_SESSION,
    creer_jeton_session,
    identifiants_valides,
    session_valide,
)

routeur = APIRouter(prefix="/auth", tags=["authentification"])


class IdentifiantsConnexion(BaseModel):
    """Identifiants de connexion ; aucun rôle n'est associé au compte."""

    username: str = Field(min_length=1, max_length=150)
    mot_de_passe: str = Field(min_length=1, max_length=1024)


@routeur.post("/login", summary="Ouvrir une session")
def ouvrir_session(
    identifiants: Annotated[IdentifiantsConnexion, Body()], requete: Request, reponse: Response
) -> dict[str, bool]:
    if not identifiants_valides(identifiants.username, identifiants.mot_de_passe):
        raise HTTPException(codes_http.NON_AUTORISE, "Nom d'utilisateur ou mot de passe invalide.")
    reponse.set_cookie(
        NOM_COOKIE_SESSION,
        creer_jeton_session(),
        max_age=DUREE_SESSION_SECONDES,
        httponly=True,
        secure=requete.url.scheme == "https",
        samesite="strict",
        path="/",
    )
    return {"authentifie": True}


@routeur.get("/session", summary="Vérifier la session")
def verifier_session(requete: Request) -> dict[str, bool]:
    return {"authentifie": session_valide(requete.cookies.get(NOM_COOKIE_SESSION))}


@routeur.post("/logout", summary="Fermer la session")
def fermer_session(requete: Request, reponse: Response) -> dict[str, bool]:
    reponse.delete_cookie(
        NOM_COOKIE_SESSION,
        secure=requete.url.scheme == "https",
        httponly=True,
        samesite="strict",
        path="/",
    )
    return {"authentifie": False}
