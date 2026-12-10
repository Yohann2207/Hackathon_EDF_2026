"""Lecture du fond GeoJSON et projection locale des coordonnées GPS."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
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
class Lieu:
    """Point nommé (commune) en longitude/latitude, avec son code et sa population si connus."""

    nom: str
    position: Point
    code: str | None = None
    population: int | None = None


def lire_lieux(chemin: Path) -> list[Lieu]:
    """Charge une FeatureCollection GeoJSON de points nommés (propriétés nom, code, population)."""
    try:
        objet = json.loads(chemin.read_text(encoding="utf-8"))
        lieux: list[Lieu] = []
        for element in objet["features"]:
            if element["geometry"]["type"] != "Point":
                raise ValueError("seuls les points sont acceptés")
            longitude, latitude = element["geometry"]["coordinates"][:2]
            if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
                raise ValueError("coordonnées WGS84 invalides")
            proprietes = element["properties"]
            code, population = proprietes.get("code"), proprietes.get("population")
            lieux.append(
                Lieu(
                    nom=str(proprietes["nom"]),
                    position=(float(longitude), float(latitude)),
                    code=str(code) if code is not None else None,
                    population=int(population) if population is not None else None,
                )
            )
        return lieux
    except (OSError, KeyError, TypeError, ValueError) as erreur:
        raise ErreurImport(f"Lieux GeoJSON invalides ({chemin.name}) : {erreur}") from erreur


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


def ecarter_positions(
    positions: Mapping[str, Point], distance_min: float, iterations: int = 200
) -> dict[str, Point]:
    """Écarte les points trop proches pour que leurs symboles ne se chevauchent pas.

    Relaxation simple et déterministe : chaque paire plus proche que ``distance_min`` est
    repoussée symétriquement le long de l'axe qui la relie, jusqu'à ce qu'aucune paire ne
    le soit plus (ou après ``iterations`` passes). Les points éloignés ne bougent pas : la
    carte reste fidèle à la géographie, à quelques unités près autour des postes groupés.
    """
    noms = sorted(positions)
    points = {nom: [*positions[nom]] for nom in noms}
    for _ in range(iterations):
        deplacement = False
        for a, b in combinations(noms, 2):
            dx, dy = points[b][0] - points[a][0], points[b][1] - points[a][1]
            distance = math.hypot(dx, dy)
            if distance >= distance_min:
                continue
            if distance < 1e-6:  # points confondus : direction arbitraire mais stable
                dx, dy, distance = 1.0, 0.0, 1.0
            poussee = (distance_min - distance) / 2 + 1e-3
            ux, uy = dx / distance, dy / distance
            points[a][0] -= ux * poussee
            points[a][1] -= uy * poussee
            points[b][0] += ux * poussee
            points[b][1] += uy * poussee
            deplacement = True
        if not deplacement:
            break
    return {nom: (round(x, 1), round(y, 1)) for nom, (x, y) in points.items()}
