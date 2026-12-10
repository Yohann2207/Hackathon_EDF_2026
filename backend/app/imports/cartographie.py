"""Lecture du fond GeoJSON et projection locale des coordonnées GPS."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from backend.app.imports.lecteurs import ErreurImport

Point = tuple[float, float]
Polygones = list[list[list[Point]]]


@dataclass(frozen=True)
class Contour:
    """Contour en longitude/latitude et informations d'attribution."""

    polygones: Polygones
    attribution: str
    source: str


def lire_contour(chemin: Path) -> Contour:
    """Charge un objet GeoJSON Feature de type Polygon ou MultiPolygon (WGS84)."""
    try:
        objet = json.loads(chemin.read_text(encoding="utf-8"))
        geometrie = objet["geometry"]
        proprietes = objet["properties"]
        polygones = geometrie["coordinates"]
        if geometrie["type"] == "Polygon":
            polygones = [polygones]
        elif geometrie["type"] != "MultiPolygon":
            raise ValueError("un polygone ou multipolygone est attendu")
        contour = [[[(float(x), float(y)) for x, y in a] for a in p] for p in polygones]
        if not contour or any(
            not p or any(len(a) < 4 or a[0] != a[-1] for a in p) for p in contour
        ):
            raise ValueError("chaque polygone doit contenir au moins un anneau fermé")
        if any(not (-180 <= x <= 180 and -90 <= y <= 90) for p in contour for a in p for x, y in a):
            raise ValueError("coordonnées WGS84 invalides")
        return Contour(contour, proprietes["attribution"], proprietes["source"])
    except (OSError, KeyError, TypeError, ValueError) as erreur:
        raise ErreurImport(f"Fond de carte GeoJSON invalide ({chemin.name}) : {erreur}") from erreur


@dataclass(frozen=True)
class Projection:
    """Projection équirectangulaire locale, avec y croissant vers le sud."""

    longitude_min: float
    latitude_max: float
    echelle: float
    correction: float
    marge: float

    @classmethod
    def cadrer(cls, points_gps: list[Point], hauteur: float, marge: float) -> Projection:
        latitude_min = min(y for _, y in points_gps)
        latitude_max = max(y for _, y in points_gps)
        return cls(
            longitude_min=min(x for x, _ in points_gps),
            latitude_max=latitude_max,
            echelle=hauteur / ((latitude_max - latitude_min) or 1.0),
            correction=math.cos(math.radians((latitude_min + latitude_max) / 2)),
            marge=marge,
        )

    def projeter(self, longitude: float, latitude: float) -> Point:
        x = self.marge + (longitude - self.longitude_min) * self.correction * self.echelle
        y = self.marge + (self.latitude_max - latitude) * self.echelle
        return round(x, 1), round(y, 1)
