"""Import complet d'un fichier dans la base.

Étapes : lecture par l'adaptateur du format → contrôle et conversion de chaque
ligne → enregistrement dans une transaction unique. Un fichier qui contient la
moindre erreur est refusé en entier (rien n'est importé) et toutes ses erreurs
sont listées.

Politique par défaut :

* **historique** : les périodes sont ajoutées ou mises à jour (la base s'enrichit) ;
* **travaux** : le nouveau programme prévisionnel **remplace** entièrement le précédent ;
* **transits** et **consommations** : les valeurs sont ajoutées ou mises à jour.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from backend.app.db import depot
from backend.app.imports.conversion import (
    convertir_consommations,
    convertir_periodes,
    convertir_transits,
    detecter_chevauchements,
)
from backend.app.imports.lecteurs import ErreurImport, LigneBrute, lire_fichier
from backend.app.models.config import NATURE_PAR_TYPE_IMPORT, Configuration, TypeImport
from backend.app.models.domaine import RapportImport, Source

#: Nombre maximal d'erreurs détaillées renvoyées à l'utilisateur.
MAX_ERREURS_DETAILLEES = 50

_SOURCE_PAR_TYPE = {"historique": Source.HISTORIQUE, "travaux": Source.PREVISIONNEL}


def importer_fichier(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    contenu: bytes,
    *,
    type_import: TypeImport,
    nom_fichier: str,
    nom_format: str | None = None,
    remplacer: bool | None = None,
    horodatage: datetime | None = None,
) -> RapportImport:
    """Importe un fichier et renvoie le compte rendu.

    Args:
        type_import: historique, travaux, transits ou consommations.
        nom_fichier: nom d'origine du fichier (journal et messages).
        nom_format: format de imports.yaml ; par défaut celui de ``par_defaut``.
        remplacer: supprimer d'abord les données de la même source ? Par défaut :
            oui pour les travaux, non pour l'historique (sans effet pour les transits).
        horodatage: date d'import enregistrée (par défaut : maintenant).

    Raises:
        ErreurImport: format inconnu, fichier illisible ou données invalides.
    """
    nom_format = nom_format or configuration.imports.par_defaut[type_import]
    format_fichier = configuration.imports.formats.get(nom_format)
    if format_fichier is None:
        raise ErreurImport(f"Format inconnu : {nom_format!r} (voir config/imports.yaml).")
    if format_fichier.nature != NATURE_PAR_TYPE_IMPORT[type_import]:
        raise ErreurImport(f"Le format {nom_format!r} ne convient pas à un import {type_import!r}.")

    lignes = lire_fichier(contenu, format_fichier)
    horodatage = horodatage or datetime.now().replace(microsecond=0)
    try:
        with connexion:
            if type_import == "transits":
                nb, remplacement, avertissements = _enregistrer_transits(
                    connexion, configuration, lignes, nom_format
                )
            elif type_import == "consommations":
                nb, remplacement, avertissements = _enregistrer_consommations(
                    connexion, configuration, lignes, nom_format
                )
            else:
                nb, remplacement, avertissements = _enregistrer_periodes(
                    connexion, configuration, lignes, nom_format, type_import, remplacer, horodatage
                )
            depot.journaliser_import(
                connexion,
                type_import=type_import,
                fichier=nom_fichier,
                format_fichier=nom_format,
                nb_enregistrements=nb,
                importe_le=horodatage,
            )
    except sqlite3.IntegrityError as erreur:
        raise ErreurImport(f"Données refusées par la base : {erreur}.") from erreur

    return RapportImport(
        type_import=type_import,
        fichier=nom_fichier,
        format=nom_format,
        nb_lignes_lues=len(lignes),
        nb_enregistrements=nb,
        remplacement=remplacement,
        avertissements=avertissements,
    )


def _enregistrer_periodes(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    lignes: list[LigneBrute],
    nom_format: str,
    type_import: str,
    remplacer: bool | None,
    horodatage: datetime,
) -> tuple[int, bool, list[str]]:
    source = _SOURCE_PAR_TYPE[type_import]
    format_fichier = configuration.imports.formats[nom_format]
    periodes, erreurs = convertir_periodes(lignes, format_fichier, configuration, source)
    _refuser_si_erreurs(erreurs)

    remplacement = (source == Source.PREVISIONNEL) if remplacer is None else remplacer
    if remplacement:
        depot.supprimer_periodes(connexion, source)
    nb = depot.enregistrer_periodes(connexion, periodes, importe_le=horodatage)
    return nb, remplacement, detecter_chevauchements(periodes)


def _enregistrer_transits(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    lignes: list[LigneBrute],
    nom_format: str,
) -> tuple[int, bool, list[str]]:
    format_fichier = configuration.imports.formats[nom_format]
    transits, erreurs = convertir_transits(lignes, format_fichier, configuration)
    _refuser_si_erreurs(erreurs)
    return depot.enregistrer_transits(connexion, transits), False, []


def _enregistrer_consommations(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    lignes: list[LigneBrute],
    nom_format: str,
) -> tuple[int, bool, list[str]]:
    format_fichier = configuration.imports.formats[nom_format]
    consommations, erreurs = convertir_consommations(lignes, format_fichier, configuration)
    _refuser_si_erreurs(erreurs)
    return depot.enregistrer_consommations(connexion, consommations), False, []


def _refuser_si_erreurs(erreurs: list[str]) -> None:
    if not erreurs:
        return
    details = erreurs[:MAX_ERREURS_DETAILLEES]
    if len(erreurs) > MAX_ERREURS_DETAILLEES:
        details.append(f"… et {len(erreurs) - MAX_ERREURS_DETAILLEES} autre(s) erreur(s).")
    raise ErreurImport(f"{len(erreurs)} erreur(s) : rien n'a été importé.", details)
