"""Géographie de l'île pour l'estimation des lignes : terre ou mer, zones protégées traversées.

Les données sont des GeoJSON en WGS84 (longitude, latitude), chargés une fois par chemin :

* le **contour** de l'île (IGN, déjà utilisé comme fond de carte) ;
* les **zones protégées** (IGN BD TOPO, ``scripts/telecharger_zones_protegees.py``).

Les calculs restent volontairement simples (test du point dans le polygone par lancer de
rayon, distances sur la sphère) : la précision visée est celle d'une estimation indicative.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from backend.app.imports.cartographie import lire_contour

Point = tuple[float, float]  # (longitude, latitude)
Anneau = Sequence[Point]
Polygone = Sequence[Anneau]  # contour extérieur puis trous éventuels

RAYON_TERRE_KM = 6371.0


def distance_km(a: Point, b: Point) -> float:
    """Distance à vol d'oiseau entre deux points (formule de haversine)."""
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * RAYON_TERRE_KM * math.asin(math.sqrt(h))


def milieux_troncons(a: Point, b: Point, nombre: int) -> list[Point]:
    """Milieux de ``nombre`` tronçons égaux du segment [a, b] (interpolation linéaire)."""
    return [
        (a[0] + (b[0] - a[0]) * (i + 0.5) / nombre, a[1] + (b[1] - a[1]) * (i + 0.5) / nombre)
        for i in range(nombre)
    ]


def _dans_anneau(point: Point, anneau: Anneau) -> bool:
    x, y = point
    dedans = False
    precedent = anneau[-1]
    for courant in anneau:
        (x1, y1), (x2, y2) = precedent, courant
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            dedans = not dedans
        precedent = courant
    return dedans


def dans_polygones(point: Point, polygones: Iterable[Polygone]) -> bool:
    """Le point est-il dans l'un des polygones (en tenant compte de leurs trous) ?"""
    return any(
        _dans_anneau(point, polygone[0]) and not any(_dans_anneau(point, t) for t in polygone[1:])
        for polygone in polygones
    )


@dataclass(frozen=True)
class ZoneProtegee:
    """Zone protégée : nature (catégorie de la couche IGN), nom et contours."""

    nature: str
    nom: str
    polygones: tuple[Polygone, ...]
    emprise: tuple[float, float, float, float]  # lon min, lat min, lon max, lat max

    def contient(self, point: Point) -> bool:
        x, y = point
        lon_min, lat_min, lon_max, lat_max = self.emprise
        inclus = lon_min <= x <= lon_max and lat_min <= y <= lat_max
        return inclus and dans_polygones(point, self.polygones)


@dataclass(frozen=True)
class Geographie:
    """Contour de l'île et zones protégées (l'un ou l'autre peut manquer)."""

    terre: tuple[Polygone, ...] | None
    zones: tuple[ZoneProtegee, ...]

    def en_mer(self, point: Point) -> bool:
        """Hors du contour de l'île (faux si le contour n'est pas connu)."""
        return self.terre is not None and not dans_polygones(point, self.terre)

    def zones_contenant(self, point: Point) -> list[ZoneProtegee]:
        return [zone for zone in self.zones if zone.contient(point)]


def _zone(element: dict) -> ZoneProtegee | None:
    geometrie = element.get("geometry") or {}
    coordonnees = geometrie.get("coordinates") or []
    polygones = [coordonnees] if geometrie.get("type") == "Polygon" else coordonnees
    polygones = tuple(
        tuple(tuple((float(x), float(y)) for x, y, *_ in anneau) for anneau in polygone)
        for polygone in polygones
        if polygone
    )
    if not polygones:
        return None
    points = [p for polygone in polygones for p in polygone[0]]
    proprietes = element.get("properties") or {}
    return ZoneProtegee(
        nature=str(proprietes.get("nature") or ""),
        nom=str(proprietes.get("nom") or proprietes.get("nature") or "zone protégée"),
        polygones=polygones,
        emprise=(
            min(x for x, _ in points),
            min(y for _, y in points),
            max(x for x, _ in points),
            max(y for _, y in points),
        ),
    )


@lru_cache(maxsize=4)
def charger_geographie(contour: Path | None, zones: Path | None) -> Geographie:
    """Charge (une fois par couple de chemins) le contour et les zones protégées."""
    terre = None
    if contour is not None and contour.is_file():
        terre = tuple(
            tuple(tuple(anneau) for anneau in polygone)
            for polygone in lire_contour(contour).polygones
        )
    zones_protegees: list[ZoneProtegee] = []
    if zones is not None and zones.is_file():
        for element in json.loads(zones.read_text(encoding="utf-8")).get("features", []):
            if (zone := _zone(element)) is not None:
                zones_protegees.append(zone)
    return Geographie(terre=terre, zones=tuple(zones_protegees))
