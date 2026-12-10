"""Route « import » : envoi d'un fichier (travaux, historique, transits, consommations)."""

from __future__ import annotations

from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Path, Query, UploadFile

from backend.app.api import codes_http
from backend.app.api.dependances import ConfigurationDep, ConnexionDep
from backend.app.api.securite import verifier_jeton_import
from backend.app.imports.service import importer_fichier
from backend.app.models.api import ErreurDetaillee
from backend.app.models.config import ParametresTeleversement, TypeImport
from backend.app.models.domaine import RapportImport

routeur = APIRouter(tags=["import"], dependencies=[Depends(verifier_jeton_import)])

#: Longueur maximale du nom de fichier conservé dans le journal.
LONGUEUR_MAX_NOM = 200


def lire_televersement(fichier: UploadFile, parametres: ParametresTeleversement) -> bytes:
    """Contrôle l'extension et la taille du fichier reçu, puis renvoie son contenu."""
    extension = PurePath(fichier.filename or "").suffix.lower()
    if extension not in parametres.extensions_autorisees:
        acceptees = ", ".join(parametres.extensions_autorisees)
        raise HTTPException(
            codes_http.TYPE_NON_SUPPORTE,
            f"Extension « {extension or 'aucune'} » refusée (acceptées : {acceptees}).",
        )
    limite = parametres.taille_max_ko * 1024
    contenu = fichier.file.read(limite + 1)
    if len(contenu) > limite:
        raise HTTPException(
            codes_http.TROP_VOLUMINEUX,
            f"Fichier trop volumineux (maximum : {parametres.taille_max_ko} Ko).",
        )
    return contenu


@routeur.post(
    "/import/{type_import}",
    summary="Importer un fichier (travaux, historique, transits, consommations)",
    responses={
        401: {"description": "Jeton d'import absent ou invalide (si un jeton est configuré)."},
        413: {"description": "Fichier trop volumineux."},
        415: {"description": "Extension de fichier refusée."},
        422: {"model": ErreurDetaillee, "description": "Fichier refusé, erreurs détaillées."},
    },
)
def importer(
    type_import: Annotated[TypeImport, Path(description="Type de données du fichier.")],
    fichier: Annotated[UploadFile, File(description="Fichier au format décrit dans imports.yaml.")],
    configuration: ConfigurationDep,
    connexion: ConnexionDep,
    remplacer: Annotated[
        bool | None,
        Query(
            description="Supprimer d'abord les données de la même source (défaut : oui pour "
            "les travaux, non pour l'historique)."
        ),
    ] = None,
) -> RapportImport:
    """Contrôle complet du fichier : s'il contient la moindre erreur, rien n'est importé et
    toutes les erreurs sont renvoyées. Un nouveau programme de travaux remplace le précédent."""
    contenu = lire_televersement(fichier, configuration.application.televersement)
    nom = PurePath(fichier.filename or "fichier").name[:LONGUEUR_MAX_NOM]
    return importer_fichier(
        connexion,
        configuration,
        contenu,
        type_import=type_import,
        nom_fichier=nom,
        remplacer=remplacer,
    )
