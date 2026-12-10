"""Crée la base SQLite (ou la met à jour) et y recopie la topologie de config/reseau.yaml.

L'opération est idempotente : relancer le script ne perd aucune donnée importée,
sauf avec --reinitialiser.

Usage (depuis la racine du dépôt) :
    python scripts/init_db.py
    python scripts/init_db.py --reinitialiser
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du dépôt

import argparse

from backend.app.db.connexion import initialiser_base
from scripts._commun import charger_configuration_ou_quitter, configurer_console


def main(arguments: list[str] | None = None) -> int:
    """Point d'entrée du script."""
    configurer_console()
    analyseur = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    analyseur.add_argument(
        "--reinitialiser",
        action="store_true",
        help="supprime la base existante : toutes les données importées sont perdues",
    )
    options = analyseur.parse_args(arguments)

    configuration = charger_configuration_ou_quitter()
    chemin = configuration.application.base_de_donnees.chemin
    if options.reinitialiser and chemin.exists():
        chemin.unlink()
        print(f"Ancienne base supprimée : {chemin}")

    initialiser_base(chemin, configuration.reseau)
    reseau = configuration.reseau
    print(
        f"Base prête : {chemin}\n"
        f"  {len(reseau.postes)} postes, {len(reseau.lignes)} lignes, "
        f"{len(reseau.transformateurs)} transformateurs synchronisés depuis reseau.yaml."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
