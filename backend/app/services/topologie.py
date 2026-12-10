"""Analyse du graphe du réseau : postes alimentés et postes sécurisés (critère N-1).

Le réseau est vu comme un multigraphe non orienté : les postes sont les sommets,
les lignes les arêtes (deux lignes peuvent relier les mêmes postes). Seules les
lignes en service sont passées à ces fonctions.

Définitions utilisées :

* **poste alimenté** : relié à au moins une source (centrale, interconnexion) ;
* **poste sécurisé** : reste alimenté après la perte de n'importe quelle ligne.
  Calcul : on ajoute une « source virtuelle » reliée à chaque source par deux
  arêtes (jamais coupées toutes les deux), puis on cherche les ponts du graphe,
  c'est-à-dire les lignes dont la perte coupe le graphe en deux. Un poste est
  sécurisé s'il reste relié à la source virtuelle quand on retire tous les ponts
  (il en est alors séparé par au moins deux chemins sans ligne commune).
"""

from __future__ import annotations

from collections import deque
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

#: Voisins d'un poste : liste de couples (poste voisin, identifiant de la ligne).
Adjacence = Mapping[str, list[tuple[str, str]]]

_SOURCE_VIRTUELLE = "__source_virtuelle__"


@dataclass(frozen=True)
class Arete:
    """Ligne vue comme une arête du graphe."""

    id: str
    a: str
    b: str


def construire_adjacence(
    postes: Iterable[str], aretes: Iterable[Arete]
) -> dict[str, list[tuple[str, str]]]:
    """Liste d'adjacence du multigraphe (chaque arête apparaît aux deux extrémités)."""
    adjacence: dict[str, list[tuple[str, str]]] = {poste: [] for poste in postes}
    for arete in aretes:
        adjacence[arete.a].append((arete.b, arete.id))
        adjacence[arete.b].append((arete.a, arete.id))
    return adjacence


def postes_atteignables(adjacence: Adjacence, depart: Iterable[str]) -> set[str]:
    """Postes reliés à au moins un des postes de départ (parcours en largeur)."""
    atteints = {poste for poste in depart if poste in adjacence}
    a_traiter = deque(atteints)
    while a_traiter:
        poste = a_traiter.popleft()
        for voisin, _ in adjacence[poste]:
            if voisin not in atteints:
                atteints.add(voisin)
                a_traiter.append(voisin)
    return atteints


def trouver_ponts(adjacence: Adjacence) -> set[str]:
    """Identifiants des lignes dont la perte déconnecte le graphe (algorithme de Tarjan).

    Version itérative (pas de limite de récursion). On ignore l'arête par laquelle
    on est arrivé grâce à son identifiant, et non grâce au sommet parent : deux
    lignes parallèles entre les mêmes postes ne sont donc jamais des ponts.
    """
    ordre: dict[str, int] = {}  # rang de découverte de chaque sommet
    remontee: dict[str, int] = {}  # plus petit rang accessible depuis le sous-arbre
    ponts: set[str] = set()

    for racine in adjacence:
        if racine in ordre:
            continue
        ordre[racine] = remontee[racine] = len(ordre)
        # Pile du parcours en profondeur : (sommet, arête d'arrivée, voisins restant à voir)
        pile = [(racine, "", iter(adjacence[racine]))]
        while pile:
            sommet, arete_arrivee, voisins = pile[-1]
            for voisin, arete in voisins:
                if arete == arete_arrivee:
                    continue
                if voisin in ordre:
                    remontee[sommet] = min(remontee[sommet], ordre[voisin])
                else:
                    ordre[voisin] = remontee[voisin] = len(ordre)
                    pile.append((voisin, arete, iter(adjacence[voisin])))
                    break
            else:
                # Tous les voisins sont traités : on remonte vers le parent.
                pile.pop()
                if pile:
                    parent = pile[-1][0]
                    remontee[parent] = min(remontee[parent], remontee[sommet])
                    if remontee[sommet] > ordre[parent]:
                        ponts.add(arete_arrivee)
    return ponts


def postes_alimentes(
    postes: Collection[str], aretes: Iterable[Arete], sources: Iterable[str]
) -> set[str]:
    """Postes reliés à au moins une source par des lignes en service."""
    return postes_atteignables(construire_adjacence(postes, aretes), sources)


def sources_isolees(
    postes: Collection[str], aretes: Iterable[Arete], sources: Iterable[str]
) -> set[str]:
    """Sources qui ne sont plus reliées à aucun autre poste par des lignes en service.

    Parcours en largeur depuis chaque source : elle est isolée si elle n'atteint qu'elle-même.
    """
    adjacence = construire_adjacence(postes, aretes)
    return {source for source in sources if postes_atteignables(adjacence, [source]) == {source}}


def _graphe_augmente(
    postes: Collection[str], aretes: Iterable[Arete], sources: Iterable[str]
) -> tuple[list[str], list[Arete]]:
    """Ajoute la source virtuelle, reliée à chaque source par deux arêtes."""
    aretes_virtuelles = [
        Arete(f"{_SOURCE_VIRTUELLE}{source}#{numero}", _SOURCE_VIRTUELLE, source)
        for source in sources
        for numero in (1, 2)
    ]
    return [*postes, _SOURCE_VIRTUELLE], [*aretes, *aretes_virtuelles]


def postes_securises(
    postes: Collection[str], aretes: Iterable[Arete], sources: Iterable[str]
) -> set[str]:
    """Postes qui restent alimentés après la perte de n'importe quelle ligne (N-1)."""
    sommets, toutes_aretes = _graphe_augmente(postes, aretes, sources)
    ponts = trouver_ponts(construire_adjacence(sommets, toutes_aretes))
    sans_ponts = construire_adjacence(sommets, (a for a in toutes_aretes if a.id not in ponts))
    return postes_atteignables(sans_ponts, [_SOURCE_VIRTUELLE]) - {_SOURCE_VIRTUELLE}


def lignes_critiques(
    postes: Collection[str], aretes: Iterable[Arete], sources: Iterable[str]
) -> dict[str, set[str]]:
    """Lignes dont la perte couperait des postes encore alimentés, avec ces postes.

    Seuls les ponts du graphe augmenté peuvent couper des postes de toutes les
    sources : on ne recalcule l'alimentation que pour ces lignes candidates.
    """
    aretes, sources = list(aretes), list(sources)
    sommets, toutes_aretes = _graphe_augmente(postes, aretes, sources)
    candidates = trouver_ponts(construire_adjacence(sommets, toutes_aretes))

    alimentes = postes_alimentes(postes, aretes, sources)
    critiques: dict[str, set[str]] = {}
    for arete in aretes:
        if arete.id not in candidates:
            continue
        restants = postes_alimentes(postes, [a for a in aretes if a.id != arete.id], sources)
        if coupes := alimentes - restants:
            critiques[arete.id] = coupes
    return critiques
