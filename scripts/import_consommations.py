"""Importe les consommations de référence des postes (MW par semaine de l'année).

Ces valeurs servent à l'analyse du secours : un poste privé d'alimentation est-il
entièrement repris par les moyens de secours (reprise_mw dans reseau.yaml) ?

Usage (depuis la racine du dépôt) :
    python scripts/import_consommations.py data/demo/consommations_postes.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du dépôt

from scripts._commun import executer_import


def main(arguments: list[str] | None = None) -> int:
    """Point d'entrée du script."""
    return executer_import("consommations", __doc__ or "", arguments)


if __name__ == "__main__":
    raise SystemExit(main())
