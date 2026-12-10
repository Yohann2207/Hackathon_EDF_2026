"""Fonctions partagées par les scripts en ligne de commande."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from backend.app.config_loader import ErreurConfiguration, charger_configuration
from backend.app.db.connexion import connexion_base, initialiser_base
from backend.app.imports import ErreurImport
from backend.app.imports.service import importer_fichier
from backend.app.models.config import Configuration, TypeImport
from backend.app.models.domaine import RapportImport


def configurer_console() -> None:
    """Sortie en UTF-8, pour des accents lisibles dans tous les terminaux (Windows compris)."""
    for flux in (sys.stdout, sys.stderr):
        reconfigurer = getattr(flux, "reconfigure", None)
        if reconfigurer is not None:
            reconfigurer(encoding="utf-8", errors="replace")


def charger_configuration_ou_quitter() -> Configuration:
    """Charge la configuration ; en cas d'erreur, l'affiche et arrête le script (code 2)."""
    try:
        return charger_configuration()
    except ErreurConfiguration as erreur:
        print(erreur, file=sys.stderr)
        raise SystemExit(2) from erreur


def afficher_rapport(rapport: RapportImport) -> None:
    """Affiche le compte rendu d'un import."""
    action = "remplacé les données précédentes par" if rapport.remplacement else "enregistré"
    print(
        f"[{rapport.type_import}] {rapport.fichier} (format {rapport.format}) : "
        f"{rapport.nb_lignes_lues} ligne(s) lue(s), {action} {rapport.nb_enregistrements} "
        "enregistrement(s)."
    )
    for avertissement in rapport.avertissements:
        print(f"  ! {avertissement}")


def afficher_erreur_import(fichier: Path, erreur: ErreurImport) -> None:
    """Affiche une erreur d'import et son détail."""
    print(f"Import refusé ({fichier.name}) : {erreur.message}", file=sys.stderr)
    for detail in erreur.details:
        print(f"  - {detail}", file=sys.stderr)


def importer_depuis_fichier(
    configuration: Configuration,
    fichier: Path,
    type_import: TypeImport,
    *,
    nom_format: str | None = None,
    remplacer: bool | None = None,
) -> RapportImport:
    """Importe un fichier local dans la base de la configuration (créée si besoin)."""
    chemin_base = configuration.application.base_de_donnees.chemin
    initialiser_base(chemin_base, configuration.reseau)
    with connexion_base(chemin_base) as connexion:
        return importer_fichier(
            connexion,
            configuration,
            fichier.read_bytes(),
            type_import=type_import,
            nom_fichier=fichier.name,
            nom_format=nom_format,
            remplacer=remplacer,
        )


def executer_import(type_import: TypeImport, description: str, arguments: list[str] | None) -> int:
    """Point d'entrée commun des scripts import_*.py."""
    configurer_console()
    analyseur = argparse.ArgumentParser(description=description)
    analyseur.add_argument("fichier", type=Path, help="fichier à importer")
    analyseur.add_argument(
        "--format",
        dest="nom_format",
        help="nom d'un format de config/imports.yaml (par défaut : celui de par_defaut)",
    )
    if type_import in ("historique", "travaux"):
        choix = analyseur.add_mutually_exclusive_group()
        choix.add_argument(
            "--remplacer",
            dest="remplacer",
            action="store_const",
            const=True,
            help="supprime d'abord toutes les périodes de la même source",
        )
        choix.add_argument(
            "--completer",
            dest="remplacer",
            action="store_const",
            const=False,
            help="ajoute ou met à jour les périodes sans rien supprimer",
        )
    options = analyseur.parse_args(arguments)

    if not options.fichier.is_file():
        print(f"Fichier introuvable : {options.fichier}", file=sys.stderr)
        return 1
    configuration = charger_configuration_ou_quitter()
    try:
        rapport = importer_depuis_fichier(
            configuration,
            options.fichier,
            type_import,
            nom_format=options.nom_format,
            remplacer=getattr(options, "remplacer", None),
        )
    except ErreurImport as erreur:
        afficher_erreur_import(options.fichier, erreur)
        return 1
    afficher_rapport(rapport)
    return 0
