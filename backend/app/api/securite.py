"""Sécurité HTTP : en-têtes de protection et jeton exigé pour les imports.

* En-têtes ajoutés à chaque réponse : pas de détection de type MIME, pas d'intégration
  dans un cadre (clickjacking), pas de référent transmis, politique de contenu stricte
  pour le front (sauf la documentation interactive, qui charge ses scripts d'un CDN).
* Jeton d'import : si la variable d'environnement configurée
  (``televersement.variable_jeton``) est définie, les routes d'import exigent
  l'en-tête ``X-Jeton-Import`` correspondant.
"""

from __future__ import annotations

import os
import secrets
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Header, HTTPException, Request, Response

from backend.app.api import codes_http
from backend.app.api.dependances import ConfigurationDep

#: Politique de contenu du front compilé (scripts et styles servis par l'application).
POLITIQUE_CONTENU = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'self'"
)
CHEMINS_SANS_POLITIQUE = ("/api/docs",)


async def ajouter_entetes_securite(
    requete: Request, suite: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Middleware HTTP : ajoute les en-têtes de sécurité à toutes les réponses."""
    reponse = await suite(requete)
    reponse.headers.setdefault("X-Content-Type-Options", "nosniff")
    reponse.headers.setdefault("X-Frame-Options", "DENY")
    reponse.headers.setdefault("Referrer-Policy", "no-referrer")
    if not requete.url.path.startswith(CHEMINS_SANS_POLITIQUE):
        reponse.headers.setdefault("Content-Security-Policy", POLITIQUE_CONTENU)
    return reponse


def verifier_jeton_import(
    configuration: ConfigurationDep,
    x_jeton_import: Annotated[str | None, Header(description="Jeton d'import, si exigé.")] = None,
) -> None:
    """Dépendance des routes d'import : contrôle le jeton s'il est configuré."""
    attendu = os.environ.get(configuration.application.televersement.variable_jeton)
    if not attendu:
        return
    if x_jeton_import is None or not secrets.compare_digest(x_jeton_import, attendu):
        raise HTTPException(codes_http.NON_AUTORISE, "Jeton d'import absent ou invalide.")
