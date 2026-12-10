"""Importe un export de la base historique des états de lignes.

Par défaut, les périodes sont ajoutées ou mises à jour (clé : ligne + début) :
réimporter un fichier plus récent complète l'historique sans doublon.

Usage (depuis la racine du dépôt) :
    python scripts/import_historique.py data/demo/historique_etats.csv
    python scripts/import_historique.py export.csv --format historique_csv --remplacer
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du dépôt

from scripts._commun import executer_import


def main(arguments: list[str] | None = None) -> int:
    """Point d'entrée du script."""
    return executer_import("historique", __doc__ or "", arguments)


if __name__ == "__main__":
    raise SystemExit(main())
