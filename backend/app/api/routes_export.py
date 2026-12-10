"""Routes « export » : schéma du réseau (SVG, PNG, PDF) et rapport Word d'une journée.

Les modules d'export (matplotlib, python-docx) ne sont importés qu'à l'appel : si ces
bibliothèques manquent, seules ces routes répondent « 501 », le reste de l'API fonctionne.
"""

from __future__ import annotations

from datetime import date, time
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response

from backend.app.api.dependances import (
    ConfigurationDep,
    ConnexionDep,
    InstantQuery,
    MaintenantDep,
    normaliser,
)
from backend.app.services.etat import etat_reseau_a
from backend.app.services.transits import transits_a

routeur = APIRouter(tags=["export"])

NON_IMPLEMENTE = 501


def _piece_jointe(contenu: bytes, type_mime: str, nom: str) -> Response:
    return Response(
        contenu,
        media_type=type_mime,
        headers={"Content-Disposition": f'attachment; filename="{nom}"'},
    )


@routeur.get("/export/docx", summary="Rapport Word d'une journée")
def rapport_word(
    jour: Annotated[date, Query(description="Jour du rapport (AAAA-MM-JJ).")],
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    heure: Annotated[
        time | None, Query(description="Heure de la situation représentée (sinon : configuration).")
    ] = None,
) -> Response:
    """Schéma du réseau, travaux et contraintes de la journée, risques N-1 et sous-schémas
    des postes concernés."""
    try:
        from backend.app.services.exports.rapport_docx import TYPE_MIME_DOCX, generer_rapport
    except ImportError as erreur:
        raise HTTPException(NON_IMPLEMENTE, f"Export Word indisponible : {erreur}") from erreur
    heure_rapport = heure or configuration.application.exports.heure_rapport
    contenu = generer_rapport(connexion, configuration, jour, heure_rapport, maintenant)
    return _piece_jointe(contenu, TYPE_MIME_DOCX, f"rapport_reseau_{jour:%Y-%m-%d}.docx")


@routeur.get("/export/{format_image}", summary="Schéma du réseau en SVG, PNG ou PDF")
def schema_image(
    format_image: Literal["svg", "png", "pdf"],
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    maintenant: MaintenantDep,
    t: InstantQuery = None,
    transits: Annotated[bool, Query(description="Afficher les transits mesurés.")] = False,
) -> Response:
    """Schéma de la situation à l'instant demandé, avec légende (rendu serveur)."""
    try:
        from backend.app.services.exports.rendu import (
            FORMATS_IMAGE,
            dessiner_reseau,
            figure_en_octets,
        )
    except ImportError as erreur:
        raise HTTPException(NON_IMPLEMENTE, f"Export indisponible : {erreur}") from erreur
    instant = normaliser(t, configuration, maintenant)
    etat = etat_reseau_a(connexion, configuration, instant, maintenant)
    mesures = (
        {m.ligne_id: m.valeur_mw for m in transits_a(connexion, configuration, instant).transits}
        if transits
        else None
    )
    figure = dessiner_reseau(
        configuration, etat, transits=mesures, titre=f"Réseau le {instant:%d/%m/%Y à %H:%M}"
    )
    contenu = figure_en_octets(figure, format_image, dpi=configuration.application.exports.dpi_png)
    return _piece_jointe(
        contenu, FORMATS_IMAGE[format_image], f"reseau_{instant:%Y-%m-%d_%Hh%M}.{format_image}"
    )
