"""Prépare une base de démonstration complète en une seule commande.

1. avec --regenerer : régénère les fichiers de data/demo/ autour de la date du jour ;
2. recrée la base SQLite (schéma et topologie de reseau.yaml) ;
3. importe l'historique, le programme de travaux et les transits de démonstration.

Usage (depuis la racine du dépôt) :
    python scripts/preparer_demo.py               # base neuve, fichiers de data/demo/ tels quels
    python scripts/preparer_demo.py --regenerer   # idem, après régénération autour d'aujourd'hui
    python scripts/preparer_demo.py --si-absente  # ne fait rien si la base existe déjà (Docker)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du dépôt

import argparse

from backend.app.chemins import DOSSIER_DEMO
from backend.app.db.connexion import initialiser_base
from backend.app.imports import ErreurImport
from scripts._commun import (
    afficher_erreur_import,
    afficher_rapport,
    charger_configuration_ou_quitter,
    configurer_console,
    importer_depuis_fichier,
)
from scripts.generer_demo import (
    FICHIERS_DEMO,
    GRAINE_PAR_DEFAUT,
    ecrire_jeu_demo,
    generer_jeu_demo,
    reference_par_defaut,
)


def main(arguments: list[str] | None = None) -> int:
    """Point d'entrée du script."""
    configurer_console()
    analyseur = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    analyseur.add_argument(
        "--regenerer", action="store_true", help="régénère data/demo/ autour d'aujourd'hui"
    )
    analyseur.add_argument(
        "--si-absente", action="store_true", help="ne fait rien si la base existe déjà"
    )
    options = analyseur.parse_args(arguments)

    configuration = charger_configuration_ou_quitter()
    chemin_base = configuration.application.base_de_donnees.chemin
    if options.si_absente and chemin_base.exists():
        print(f"Base existante conservée : {chemin_base}")
        return 0

    if options.regenerer:
        jeu = generer_jeu_demo(configuration, reference_par_defaut(), GRAINE_PAR_DEFAUT)
        ecrire_jeu_demo(jeu, configuration, DOSSIER_DEMO)
        print(f"Fichiers de démonstration régénérés dans {DOSSIER_DEMO}")

    if chemin_base.exists():
        chemin_base.unlink()
    initialiser_base(chemin_base, configuration.reseau)
    print(f"Base créée : {chemin_base}")

    for type_import, nom_fichier in FICHIERS_DEMO.items():
        fichier = DOSSIER_DEMO / nom_fichier
        try:
            rapport = importer_depuis_fichier(configuration, fichier, type_import)
        except ErreurImport as erreur:
            afficher_erreur_import(fichier, erreur)
            return 1
        afficher_rapport(rapport)
    print("Démonstration prête : lancez l'API (voir README.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
