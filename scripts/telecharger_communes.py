"""Télécharge les communes de Corse (open data) : emplacements candidats de nouveaux postes.

Source : API Géo de l'État (https://geo.api.gouv.fr), données INSEE / IGN sous Licence
Ouverte. Chaque commune devient un point GeoJSON (centre de la commune) avec son nom,
son code INSEE et sa population. Le fichier produit est cité par
``imports.yaml › reference_edf.emplacements_geographiques`` et projeté avec les postes
lors de l'import du classeur EDF.

Usage (depuis la racine du dépôt) :
    python scripts/telecharger_communes.py
    python scripts/telecharger_communes.py --departements 2A 2B --sortie autre.geojson
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.chemins import RACINE_DEPOT

API_GEO = "https://geo.api.gouv.fr/departements/{departement}/communes?fields=nom,code,centre,population&format=json"
SORTIE_DEFAUT = RACINE_DEPOT / "config" / "geographie" / "villages_corse.geojson"
DELAI_S = 30


def telecharger(departement: str) -> list[dict]:
    """Communes d'un département, telles que renvoyées par l'API Géo."""
    requete = urllib.request.Request(
        API_GEO.format(departement=departement), headers={"User-Agent": "htb-corse-prototype"}
    )
    with urllib.request.urlopen(requete, timeout=DELAI_S) as reponse:
        return json.load(reponse)


def en_geojson(communes: list[dict]) -> dict:
    """FeatureCollection de points, triée par nom."""
    elements = [
        {
            "type": "Feature",
            "properties": {
                "nom": commune["nom"],
                "code": commune["code"],
                "population": commune.get("population"),
            },
            "geometry": commune["centre"],
        }
        for commune in sorted(communes, key=lambda c: c["nom"])
        if commune.get("centre")
    ]
    return {
        "type": "FeatureCollection",
        "properties": {
            "attribution": "INSEE / IGN via API Géo (geo.api.gouv.fr) · Licence Ouverte",
            "source": "https://geo.api.gouv.fr/decoupage-administratif/communes",
        },
        "features": elements,
    }


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyseur.add_argument("--departements", nargs="+", default=["2A", "2B"])
    analyseur.add_argument("--sortie", type=Path, default=SORTIE_DEFAUT)
    options = analyseur.parse_args()

    communes = [c for d in options.departements for c in telecharger(d)]
    contenu = json.dumps(en_geojson(communes), ensure_ascii=False, indent=1) + "\n"
    options.sortie.write_text(contenu, encoding="utf-8", newline="\n")
    print(f"{len(communes)} communes enregistrées dans {options.sortie}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
