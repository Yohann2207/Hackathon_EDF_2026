"""Importe le fichier d'export du programme prévisionnel des travaux.

Par défaut, le nouveau programme REMPLACE entièrement le précédent (un export du
programme est toujours complet). Option --completer pour seulement ajouter.

Usage (depuis la racine du dépôt) :
    python scripts/import_travaux.py data/demo/programme_travaux.csv
    python scripts/import_travaux.py export.csv --completer
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du dépôt

from scripts._commun import executer_import


def main(arguments: list[str] | None = None) -> int:
    """Point d'entrée du script."""
    return executer_import("travaux", __doc__ or "", arguments)


if __name__ == "__main__":
    raise SystemExit(main())
