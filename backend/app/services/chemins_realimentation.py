"""Recherche de chemins de réalimentation dans le graphe du réseau (fonctions pures).

Un poste hors tension n'est relié à aucune source par des lignes en service. Pour le
réalimenter, il faut **fermer** des lignes aujourd'hui hors service jusqu'à rejoindre
un poste alimenté. C'est un problème de plus court chemin pondéré :

* traverser une ligne **en service** ne coûte aucune manœuvre ;
* traverser une ligne **hors service** coûte une manœuvre (sa fermeture) ;
* le coût est le couple ``(manœuvres, longueur en km)`` : on minimise d'abord le nombre
  de manœuvres, la longueur départage les chemins à égalité.

La recherche part du poste à réalimenter (algorithme de Dijkstra) et s'arrête au premier
poste alimenté rencontré. Les variantes s'obtiennent en interdisant tour à tour chacune
des lignes à fermer d'un chemin déjà trouvé (méthode de Lawler) : on obtient les chemins
suivants dans l'ordre croissant de coût.
"""

from __future__ import annotations

import heapq
import itertools
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

#: Coût d'un chemin : (nombre de manœuvres, longueur cumulée en km).
Cout = tuple[int, float]


@dataclass(frozen=True)
class Liaison:
    """Ligne vue comme une arête du graphe de recherche."""

    id: str
    a: str
    b: str
    en_service: bool
    longueur_km: float

    def autre_extremite(self, poste: str) -> str:
        """Poste situé à l'autre bout de la ligne."""
        return self.b if poste == self.a else self.a

    @property
    def cout(self) -> Cout:
        """Une manœuvre si la ligne est à fermer, aucune sinon."""
        return (0 if self.en_service else 1, self.longueur_km)


@dataclass(frozen=True)
class Chemin:
    """Chemin de la source au poste visé : ``postes[i]`` et ``postes[i+1]`` sont reliés par
    ``lignes[i]``."""

    postes: tuple[str, ...]
    lignes: tuple[str, ...]
    cout: Cout


def plus_court_chemin(
    cible: str,
    alimentes: Collection[str],
    liaisons: Iterable[Liaison],
    interdites: Collection[str] = frozenset(),
) -> Chemin | None:
    """Chemin de coût minimal reliant un poste alimenté à ``cible``, ou None s'il n'en existe pas.

    Args:
        cible: poste à réalimenter.
        alimentes: postes déjà alimentés (points d'arrivée possibles).
        liaisons: toutes les lignes du réseau, en service ou non.
        interdites: lignes qui ne doivent pas être empruntées.
    """
    voisins: dict[str, list[Liaison]] = {}
    for liaison in liaisons:
        if liaison.id in interdites:
            continue
        voisins.setdefault(liaison.a, []).append(liaison)
        voisins.setdefault(liaison.b, []).append(liaison)

    meilleur: dict[str, Cout] = {cible: (0, 0.0)}
    precedent: dict[str, tuple[str, str]] = {}  # poste → (poste plus proche de la cible, ligne)
    ordre = itertools.count()  # départage les égalités sans comparer les noms de postes
    file: list[tuple[int, float, int, str]] = [(0, 0.0, next(ordre), cible)]
    while file:
        manoeuvres, longueur, _, poste = heapq.heappop(file)
        if (manoeuvres, longueur) > meilleur[poste]:
            continue  # entrée périmée : un meilleur coût a été trouvé depuis
        if poste in alimentes:
            return _reconstruire(poste, precedent, (manoeuvres, longueur))
        for liaison in voisins.get(poste, []):
            suivant = liaison.autre_extremite(poste)
            cout = (manoeuvres + liaison.cout[0], longueur + liaison.cout[1])
            if suivant not in meilleur or cout < meilleur[suivant]:
                meilleur[suivant] = cout
                precedent[suivant] = (poste, liaison.id)
                heapq.heappush(file, (*cout, next(ordre), suivant))
    return None


def _reconstruire(source: str, precedent: Mapping[str, tuple[str, str]], cout: Cout) -> Chemin:
    """Remonte les prédécesseurs de la source jusqu'à la cible (l'ordre est déjà le bon)."""
    postes, lignes = [source], []
    while postes[-1] in precedent:
        suivant, ligne = precedent[postes[-1]]
        postes.append(suivant)
        lignes.append(ligne)
    return Chemin(tuple(postes), tuple(lignes), (cout[0], round(cout[1], 3)))


def chemins_alternatifs(
    cible: str,
    alimentes: Collection[str],
    liaisons: Iterable[Liaison],
    maximum: int,
    interdites: Collection[str] = frozenset(),
) -> list[Chemin]:
    """Jusqu'à ``maximum`` chemins distincts (par leurs lignes à fermer), du moins coûteux
    au plus coûteux. Les lignes ``interdites`` ne sont jamais empruntées."""
    liaisons = list(liaisons)
    en_service = {liaison.id: liaison.en_service for liaison in liaisons}

    def a_fermer(chemin: Chemin) -> frozenset[str]:
        return frozenset(ligne for ligne in chemin.lignes if not en_service[ligne])

    base = frozenset(interdites)
    premier = plus_court_chemin(cible, alimentes, liaisons, base)
    if premier is None:
        return []
    ordre = itertools.count()
    # File de candidats : (coût, rang d'insertion, chemin, lignes interdites pour l'obtenir)
    candidats = [(premier.cout, next(ordre), premier, base)]
    deja_vus: set[frozenset[str]] = set()
    retenus: list[Chemin] = []
    while candidats and len(retenus) < maximum:
        _, _, chemin, interdites = heapq.heappop(candidats)
        fermetures = a_fermer(chemin)
        if fermetures in deja_vus:
            continue
        deja_vus.add(fermetures)
        retenus.append(chemin)
        for ligne in sorted(fermetures):
            suivantes = interdites | {ligne}
            variante = plus_court_chemin(cible, alimentes, liaisons, suivantes)
            if variante is not None:
                heapq.heappush(candidats, (variante.cout, next(ordre), variante, suivantes))
    return retenus
