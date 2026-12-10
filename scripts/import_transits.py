"""Importe des mesures de transit (export d'une base séparée).

Les mesures sont ajoutées ou remplacées (clé : ligne + horodatage).

Usage (depuis la racine du dépôt) :
    python scripts/import_transits.py data/demo/transits.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du dépôt

from scripts._commun import executer_import


def main(arguments: list[str] | None = None) -> int:
    """Point d'entrée du script."""
    return executer_import("transits", __doc__ or "", arguments)


if __name__ == "__main__":
    raise SystemExit(main())
