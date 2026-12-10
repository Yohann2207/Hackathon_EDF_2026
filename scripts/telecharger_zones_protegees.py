"""Télécharge les zones protégées de Corse (open data IGN) pour l'estimation du coût des lignes.

Source : couche BD TOPO « parc_ou_reserve » du service WFS de la Géoplateforme IGN
(https://data.geopf.fr/wfs), sous Licence Ouverte : sites Natura 2000, réserves naturelles,
arrêtés de protection de biotope, terrains du Conservatoire du littoral, Parc naturel
régional, etc. Les contours sont simplifiés (Douglas-Peucker) pour rester légers, puis
enregistrés avec leur catégorie de coût (voir config/couts.yaml › zones).

Usage (depuis la racine du dépôt) :
    python scripts/telecharger_zones_protegees.py
    python scripts/telecharger_zones_protegees.py --tolerance 0.0005
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.chemins import RACINE_DEPOT

WFS = "https://data.geopf.fr/wfs/ows"
COUCHE = "BDTOPO_V3:parc_ou_reserve"
#: Emprise de la Corse (longitude min, latitude min, longitude max, latitude max).
EMPRISE_CORSE = (8.5, 41.3, 9.6, 43.05)
SORTIE_DEFAUT = RACINE_DEPOT / "config" / "geographie" / "zones_protegees_corse.geojson"
DELAI_S = 120
#: Tolérance de simplification par défaut, en degrés (≈ 100 m).
TOLERANCE_DEFAUT = 0.001

Point = tuple[float, float]


def telecharger() -> list[dict[str, Any]]:
    """Zones de la couche BD TOPO dans l'emprise de la Corse (GeoJSON, WGS84)."""
    parametres = {
        "SERVICE": "WFS",
        "VERSION": "2.0.0",
        "REQUEST": "GetFeature",
        "TYPENAMES": COUCHE,
        "OUTPUTFORMAT": "application/json",
        "SRSNAME": "CRS:84",
        "BBOX": ",".join(map(str, EMPRISE_CORSE)) + ",CRS:84",
        "COUNT": "1000",
    }
    requete = urllib.request.Request(
        f"{WFS}?{urllib.parse.urlencode(parametres)}", headers={"User-Agent": "htb-corse-prototype"}
    )
    with urllib.request.urlopen(requete, timeout=DELAI_S) as reponse:
        return json.load(reponse)["features"]


def _distance_au_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == dy == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def simplifier(points: list[Point], tolerance: float) -> list[Point]:
    """Douglas-Peucker itératif : garde les points qui s'écartent de plus de ``tolerance``."""
    if len(points) <= 4:
        return points
    garder = [False] * len(points)
    garder[0] = garder[-1] = True
    pile = [(0, len(points) - 1)]
    while pile:
        debut, fin = pile.pop()
        ecart, rang = 0.0, -1
        for i in range(debut + 1, fin):
            d = _distance_au_segment(points[i], points[debut], points[fin])
            if d > ecart:
                ecart, rang = d, i
        if ecart > tolerance:
            garder[rang] = True
            pile += [(debut, rang), (rang, fin)]
    return [p for p, g in zip(points, garder, strict=True) if g]


def _anneaux(geometrie: dict[str, Any]) -> list[list[list[Point]]]:
    coordonnees = geometrie["coordinates"]
    return [coordonnees] if geometrie["type"] == "Polygon" else coordonnees


def en_geojson(zones: list[dict[str, Any]], tolerance: float) -> dict[str, Any]:
    """FeatureCollection simplifiée : nature, nature détaillée et nom de chaque zone."""
    elements = []
    for zone in zones:
        if not zone.get("geometry"):
            continue
        polygones = []
        for polygone in _anneaux(zone["geometry"]):
            anneaux = []
            for anneau in polygone:
                points = [(x, y) for x, y, *_ in anneau]
                # Une petite zone qui s'effondrerait est simplifiée plus finement.
                garde = next(
                    (
                        simplifie
                        for t in (tolerance, tolerance / 4, tolerance / 16)
                        if len(simplifie := simplifier(points, t)) >= 4
                    ),
                    points,
                )
                anneaux.append([[round(x, 5), round(y, 5)] for x, y in garde])
            anneaux = [a for a in anneaux if len(a) >= 4]
            if anneaux:
                polygones.append(anneaux)
        if not polygones:
            continue
        proprietes = zone["properties"]
        elements.append(
            {
                "type": "Feature",
                "properties": {
                    "nature": proprietes.get("nature"),
                    "nature_detaillee": proprietes.get("nature_detaillee"),
                    "nom": proprietes.get("toponyme"),
                },
                "geometry": {"type": "MultiPolygon", "coordinates": polygones},
            }
        )
    return {
        "type": "FeatureCollection",
        "properties": {
            "attribution": "IGN BD TOPO (parcs et réserves) · Licence Ouverte",
            "source": "https://data.geopf.fr/wfs/ows?typeNames=BDTOPO_V3:parc_ou_reserve",
            "simplification_degres": tolerance,
        },
        "features": elements,
    }


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyseur.add_argument("--sortie", type=Path, default=SORTIE_DEFAUT)
    analyseur.add_argument("--tolerance", type=float, default=TOLERANCE_DEFAUT)
    options = analyseur.parse_args()

    zones = telecharger()
    contenu = en_geojson(zones, options.tolerance)
    options.sortie.write_text(
        json.dumps(contenu, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    taille = options.sortie.stat().st_size // 1024
    print(f"{len(contenu['features'])} zones enregistrées dans {options.sortie} ({taille} Ko)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
