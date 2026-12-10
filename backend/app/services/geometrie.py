"""Géométrie du schéma : tracé des lignes entre les postes.

Le tracé est calculé une seule fois côté serveur et publié par l'API, pour que le
front (SVG interactif) et les exports (matplotlib) dessinent exactement les mêmes
lignes.
"""

from __future__ import annotations

import math
from collections import defaultdict
from itertools import pairwise

from backend.app.models.config import ConfigReseau, Ligne, Poste

Point = tuple[float, float]

#: Position (fraction de la longueur) des points intermédiaires d'une ligne parallèle.
_POSITIONS_INTERMEDIAIRES = (0.2, 0.8)


def tracer_lignes(reseau: ConfigReseau) -> dict[str, list[Point]]:
    """Tracé de chaque ligne : poste de départ, points « via », poste d'arrivée.

    Les lignes qui relient les mêmes postes sont écartées symétriquement les unes
    des autres (``ecart_lignes_paralleles`` dans reseau.yaml) ; leurs extrémités
    restent au centre des postes.
    """
    groupes: dict[frozenset[str], list[Ligne]] = defaultdict(list)
    for ligne in reseau.lignes:
        groupes[frozenset((ligne.poste_a, ligne.poste_b))].append(ligne)

    traces: dict[str, list[Point]] = {}
    for paralleles in groupes.values():
        nombre = len(paralleles)
        for rang, ligne in enumerate(paralleles):
            decalage = (rang - (nombre - 1) / 2) * reseau.ecart_lignes_paralleles
            traces[ligne.id] = _tracer(ligne, reseau.postes_par_id, decalage)
    return traces


def _tracer(ligne: Ligne, postes: dict[str, Poste], decalage: float) -> list[Point]:
    depart, arrivee = postes[ligne.poste_a], postes[ligne.poste_b]
    if depart.x is None or depart.y is None or arrivee.x is None or arrivee.y is None:
        return []
    a, b = (depart.x, depart.y), (arrivee.x, arrivee.y)
    if decalage == 0:
        return [a, *ligne.via, b]

    # Normale calculée dans un sens canonique (extrémités triées) : deux lignes
    # parallèles décrites dans des sens opposés sont bien écartées de part et d'autre.
    (x1, y1), (x2, y2) = sorted((a, b))
    longueur = math.hypot(x2 - x1, y2 - y1) or 1.0
    nx, ny = -(y2 - y1) / longueur * decalage, (x2 - x1) / longueur * decalage

    if ligne.via:
        intermediaires = [(x + nx, y + ny) for x, y in ligne.via]
    else:
        intermediaires = [
            (a[0] + (b[0] - a[0]) * f + nx, a[1] + (b[1] - a[1]) * f + ny)
            for f in _POSITIONS_INTERMEDIAIRES
        ]
    return [a, *intermediaires, b]


def milieu(trace: list[Point]) -> Point:
    """Point situé à mi-longueur d'un tracé (pour placer une étiquette ou une flèche)."""
    segments = list(pairwise(trace))
    restant = sum(math.dist(p, q) for p, q in segments) / 2
    for p, q in segments:
        longueur = math.dist(p, q)
        if longueur > 0 and restant <= longueur:
            f = restant / longueur
            return (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)
        restant -= longueur
    return trace[-1]
