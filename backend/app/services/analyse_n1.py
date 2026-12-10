"""Analyse N-1 du réseau dans une situation donnée (« cœur du défi »).

Calculée à partir des lignes en service :

* **postes hors tension** : plus reliés à aucune source d'énergie ;
* **lignes critiques** : lignes en service dont la perte couperait des postes
  encore alimentés (avec la liste de ces postes) ;
* **postes en antenne** : postes sécurisés quand toutes les lignes sont en service,
  mais qu'une seule perte de ligne suffirait désormais à couper.

Les postes structurellement en antenne (une seule ligne, comme un cap) ne sont
pas signalés « en antenne » : ils le sont en permanence. Leur ligne apparaît en
revanche parmi les lignes critiques.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from backend.app.models.config import ConfigReseau
from backend.app.models.domaine import EtatLigne, RisqueN1
from backend.app.services.secours import ContexteSecours
from backend.app.services.topologie import (
    Arete,
    lignes_critiques,
    postes_alimentes,
    postes_securises,
)


@dataclass(frozen=True)
class AnalyseN1:
    """Résultat de l'analyse N-1 d'une situation."""

    hors_tension: frozenset[str]
    en_antenne: frozenset[str]
    lignes_critiques: Mapping[str, frozenset[str]]
    """Ligne critique → postes que sa perte couperait."""

    def lignes_critiques_du_poste(self, poste_id: str) -> list[str]:
        """Lignes dont la perte couperait ce poste."""
        critiques = self.lignes_critiques.items()
        return sorted(ligne for ligne, postes in critiques if poste_id in postes)


def analyser_n1(etat_par_ligne: Mapping[str, EtatLigne], reseau: ConfigReseau) -> AnalyseN1:
    """Analyse N-1 : une ligne absente de ``etat_par_ligne`` est considérée en service."""
    postes = [poste.id for poste in reseau.postes]
    sources = reseau.ids_sources
    if not sources:
        return AnalyseN1(frozenset(), frozenset(), {})
    toutes = [Arete(ligne.id, ligne.poste_a, ligne.poste_b) for ligne in reseau.lignes]
    en_service = [
        arete
        for arete in toutes
        if arete.id not in etat_par_ligne or etat_par_ligne[arete.id].en_service
    ]

    hors_tension = set(postes) - postes_alimentes(postes, en_service, sources)
    securises_en_temps_normal = postes_securises(postes, toutes, sources)
    securises_maintenant = postes_securises(postes, en_service, sources)
    return AnalyseN1(
        hors_tension=frozenset(hors_tension),
        en_antenne=frozenset(securises_en_temps_normal - securises_maintenant - hors_tension),
        lignes_critiques={
            ligne: frozenset(coupes)
            for ligne, coupes in lignes_critiques(postes, en_service, sources).items()
        },
    )


def ordonner_postes(postes: Iterable[str], reseau: ConfigReseau) -> list[str]:
    """Postes dans l'ordre de reseau.yaml."""
    ordre = {poste.id: rang for rang, poste in enumerate(reseau.postes)}
    return sorted(postes, key=ordre.__getitem__)


def risques_n1(
    analyse: AnalyseN1, reseau: ConfigReseau, secours: ContexteSecours | None = None
) -> list[RisqueN1]:
    """Lignes critiques triées, avec les postes coupés et, si possible, leur bilan de secours."""
    risques: list[RisqueN1] = []
    for ligne, postes in sorted(analyse.lignes_critiques.items()):
        coupes = ordonner_postes(postes, reseau)
        bilans = secours.bilans(coupes, reseau) if secours else []
        deficits = [b.deficit_mw for b in bilans if b.deficit_mw is not None]
        risques.append(
            RisqueN1(
                ligne_id=ligne,
                postes_coupes=coupes,
                bilans=bilans,
                deficit_total_mw=round(sum(deficits), 2) if deficits else None,
            )
        )
    return risques
