"""Analyse des possibilités de secours (capacités de reprise).

Pour un poste privé d'alimentation (ou qui le serait si une ligne critique tombait),
on compare sa consommation de référence pour la semaine de l'instant observé à la
puissance que les moyens de secours peuvent reprendre pendant la saison
(``reprise_mw`` du poste dans reseau.yaml).

Exemple : 20 MW à reprendre, 15 MW de reprise possible → déficit de 5 MW, secours partiel.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from backend.app.db import depot
from backend.app.models.config import ConfigReseau, Configuration, Poste, Saison
from backend.app.models.domaine import BilanSecours, Contrainte

StatutSecours = Literal["couvert", "partiel", "aucun", "inconnu"]

#: Semaine utilisée quand les données n'ont pas de semaine 53.
DERNIERE_SEMAINE_ORDINAIRE = 52


def semaine_de(instant: datetime) -> int:
    """Numéro de semaine ISO (1 à 53)."""
    return instant.isocalendar().week


def saison_de(instant: datetime, mois_hiver: Collection[int]) -> Saison:
    """Saison de l'instant, d'après les mois d'hiver configurés."""
    return "hiver" if instant.month in mois_hiver else "ete"


def bilan_secours(poste: Poste, consommation: float | None, saison: Saison) -> BilanSecours:
    """Compare la consommation à la capacité de reprise de la saison."""
    reprise = poste.reprise_mw.get(saison)
    if consommation is None or reprise is None:
        return BilanSecours(
            poste_id=poste.id,
            consommation_mw=consommation,
            reprise_mw=reprise,
            deficit_mw=None,
            statut="inconnu",
        )
    deficit = round(max(0.0, consommation - reprise), 2)
    return BilanSecours(
        poste_id=poste.id,
        consommation_mw=consommation,
        reprise_mw=reprise,
        deficit_mw=deficit,
        statut=_statut(deficit, reprise),
    )


def _statut(deficit: float, reprise: float) -> StatutSecours:
    """Couvert si rien ne manque ; sinon partiel, ou aucun secours si la reprise est nulle."""
    if deficit == 0:
        return "couvert"
    return "partiel" if reprise > 0 else "aucun"


@dataclass(frozen=True)
class ContexteSecours:
    """Données du bilan à un instant : consommations de la semaine et saison."""

    consommations: Mapping[str, float]
    saison: Saison

    def bilans(self, postes: Iterable[str], reseau: ConfigReseau) -> list[BilanSecours]:
        """Bilan de chaque poste cité, dans l'ordre fourni."""
        return [
            bilan_secours(reseau.postes_par_id[poste], self.consommations.get(poste), self.saison)
            for poste in postes
        ]


def contexte_secours(
    connexion: sqlite3.Connection, configuration: Configuration, instant: datetime
) -> ContexteSecours | None:
    """Contexte du bilan à l'instant, ou None si l'analyse du secours est désactivée."""
    parametres = configuration.contraintes.secours
    if parametres is None or not parametres.actif:
        return None
    semaine = semaine_de(instant)
    consommations = depot.lire_consommations_semaine(connexion, semaine)
    if not consommations and semaine > DERNIERE_SEMAINE_ORDINAIRE:
        consommations = depot.lire_consommations_semaine(connexion, DERNIERE_SEMAINE_ORDINAIRE)
    return ContexteSecours(consommations, saison_de(instant, parametres.mois_hiver))


def _mw(valeur: float | None) -> str:
    return "?" if valeur is None else f"{valeur:.1f}"


def contraintes_secours(
    bilans: Sequence[BilanSecours], configuration: Configuration
) -> list[Contrainte]:
    """Une contrainte par poste hors tension dont le secours ne couvre pas la consommation."""
    parametres = configuration.contraintes.secours
    if parametres is None or not parametres.actif:
        return []
    contraintes: list[Contrainte] = []
    for bilan in bilans:
        if not bilan.deficit_mw:
            continue
        poste = configuration.reseau.postes_par_id[bilan.poste_id]
        message = parametres.message.format(
            id=poste.id,
            nom=poste.nom,
            consommation=_mw(bilan.consommation_mw),
            reprise=_mw(bilan.reprise_mw),
            deficit=_mw(bilan.deficit_mw),
        )
        contraintes.append(
            Contrainte(
                id=f"SEC-{poste.id}",
                type=parametres.type,
                gravite=parametres.gravite,
                message=message,
                origine="secours",
                postes=[poste.id],
                valeur_mw=bilan.deficit_mw,
            )
        )
    return contraintes
