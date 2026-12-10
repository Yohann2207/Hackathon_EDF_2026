"""Analyse des possibilités de secours (capacités de reprise).

Pour un poste privé d'alimentation (ou qui le serait si une ligne critique tombait),
on compare sa consommation de référence pour la semaine de l'instant observé à la
puissance que les moyens de secours peuvent reprendre pendant la saison
(``reprise_mw`` du poste dans reseau.yaml).

Exemple : 20 MW à reprendre, 15 MW de reprise possible → déficit de 5 MW, secours partiel.

Les **liaisons de secours** (« sous-lignes », :func:`liaisons_secours`) exposent ces
données poste par poste et semaine par semaine : la liaison est *activable* une semaine
donnée si sa capacité de reprise de la saison couvre toute la consommation de la semaine.
:func:`evaluer_secours` répond à « ce poste peut-il être secouru à cet instant ? ».
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from backend.app.db import depot
from backend.app.models.config import ConfigReseau, Configuration, ParametresSecours, Poste, Saison
from backend.app.models.domaine import (
    BilanSecours,
    Contrainte,
    EvaluationSecours,
    LiaisonSecours,
    SemaineSecours,
)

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
    _, consommations = _consommations_semaine(connexion, semaine_de(instant))
    return ContexteSecours(consommations, saison_de(instant, parametres.mois_hiver))


# --- Liaisons de secours (« sous-lignes ») ---------------------------------------------------

PREFIXE_LIAISON = "SEC-"


@dataclass(frozen=True)
class OrigineSecours:
    """D'où vient le secours d'un poste, et avec quelle certitude."""

    postes: list[str]
    origine: Literal["renseignee", "deduite", "a_confirmer"]
    candidats: list[str]


def origine_secours(poste: Poste, reseau: ConfigReseau) -> OrigineSecours:
    """Postes qui réalimentent ``poste`` par ses liaisons de secours.

    1. ``secours_depuis`` renseigné dans reseau.yaml (réponse d'EDF) : il fait foi ;
    2. sinon, si toutes les lignes HTB du poste aboutissent au même voisin (liaison unique,
       un ou plusieurs circuits), le secours est supposé venir de ce voisin ;
    3. sinon, l'origine est à confirmer : les voisins HTB sont proposés, du plus proche
       au plus éloigné sur le schéma.
    """
    if poste.secours_depuis:
        return OrigineSecours(list(poste.secours_depuis), "renseignee", [])
    voisins = {
        ligne.poste_b if ligne.poste_a == poste.id else ligne.poste_a
        for ligne in reseau.lignes_du_poste(poste.id)
    }
    if len(voisins) == 1:
        return OrigineSecours(sorted(voisins), "deduite", [])
    return OrigineSecours([], "a_confirmer", sorted(voisins, key=_distance_a(poste, reseau)))


def _distance_a(poste: Poste, reseau: ConfigReseau) -> Callable[[str], tuple[float, str]]:
    """Clé de tri : distance sur le schéma au poste (inconnue : en dernier), puis identifiant."""

    def distance(autre: str) -> tuple[float, str]:
        voisin = reseau.postes_par_id[autre]
        if poste.x is None or poste.y is None or voisin.x is None or voisin.y is None:
            return (math.inf, autre)
        return (math.hypot(voisin.x - poste.x, voisin.y - poste.y), autre)

    return distance


class LiaisonInconnue(KeyError):
    """Aucun poste ne dispose de liaison de secours sous cet identifiant."""


def saison_de_semaine(semaine: int, annee: int, mois_hiver: Collection[int]) -> Saison:
    """Saison d'une semaine ISO, d'après le mois de son jeudi (repli : semaine 52)."""
    try:
        jeudi = date.fromisocalendar(annee, semaine, 4)
    except ValueError:  # semaine 53 absente de cette année
        jeudi = date.fromisocalendar(annee, DERNIERE_SEMAINE_ORDINAIRE, 4)
    return "hiver" if jeudi.month in mois_hiver else "ete"


def semaine_secours(
    poste: Poste, semaine: int, consommation: float | None, saison: Saison
) -> SemaineSecours:
    """Condition d'activation de la liaison de secours d'un poste pour une semaine."""
    bilan = bilan_secours(poste, consommation, saison)
    return SemaineSecours(
        semaine=semaine,
        saison=saison,
        consommation_mw=bilan.consommation_mw,
        reprise_mw=bilan.reprise_mw,
        deficit_mw=bilan.deficit_mw,
        statut=bilan.statut,
        activable=bilan.statut == "couvert",
    )


def liaisons_secours(
    connexion: sqlite3.Connection, configuration: Configuration, annee: int
) -> list[LiaisonSecours]:
    """Liaison de secours de chaque poste qui a une capacité de reprise ou une consommation.

    Les semaines sont celles de la matrice des consommations ; la saison de chaque semaine
    est calculée pour l'année demandée (mois d'hiver de contraintes.yaml › secours).
    """
    mois_hiver = _mois_hiver(configuration)
    par_poste: dict[str, dict[int, float]] = {}
    for mesure in depot.lire_consommations(connexion):
        par_poste.setdefault(mesure.poste_id, {})[mesure.semaine] = mesure.valeur_mw
    semaines = sorted({s for valeurs in par_poste.values() for s in valeurs})

    liaisons: list[LiaisonSecours] = []
    for poste in configuration.reseau.postes:
        consommations = par_poste.get(poste.id, {})
        if not poste.reprise_mw and not consommations:
            continue
        detail = [
            semaine_secours(poste, s, consommations.get(s), saison_de_semaine(s, annee, mois_hiver))
            for s in semaines
        ]
        origine = origine_secours(poste, configuration.reseau)
        liaisons.append(
            LiaisonSecours(
                id=f"{PREFIXE_LIAISON}{poste.id}",
                poste_id=poste.id,
                nom_poste=poste.nom,
                postes_secours=origine.postes,
                origine=origine.origine,
                candidats=origine.candidats,
                reprise_mw=dict(poste.reprise_mw),
                semaines=detail,
                semaines_activables=sum(s.activable for s in detail),
            )
        )
    return liaisons


def evaluer_secours(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    poste_id: str,
    instant: datetime,
    *,
    hors_tension: Collection[str] | None = None,
) -> EvaluationSecours:
    """La liaison de secours d'un poste est-elle activable à cet instant ?

    Args:
        hors_tension: postes hors tension à cet instant (par l'état réel ou une simulation) ;
            None si inconnu.

    Raises:
        LiaisonInconnue: poste inconnu.
    """
    poste = configuration.reseau.postes_par_id.get(poste_id)
    if poste is None:
        raise LiaisonInconnue(poste_id)
    semaine, consommations = _consommations_semaine(connexion, semaine_de(instant))
    consommation = consommations.get(poste_id)
    saison = saison_de(instant, _mois_hiver(configuration))
    alimente = None if hors_tension is None else poste_id not in hors_tension
    postes_secours = origine_secours(poste, configuration.reseau).postes
    secours_alimentes = (
        None
        if hors_tension is None or not postes_secours
        else all(p not in hors_tension for p in postes_secours)
    )
    return EvaluationSecours(
        instant=instant,
        liaison_id=f"{PREFIXE_LIAISON}{poste_id}",
        poste_id=poste_id,
        alimente=alimente,
        secours_necessaire=alimente is False,
        postes_secours=postes_secours,
        postes_secours_alimentes=secours_alimentes,
        semaine=semaine_secours(poste, semaine, consommation, saison),
    )


def _mois_hiver(configuration: Configuration) -> list[int]:
    """Mois d'hiver configurés, ou valeur par défaut du modèle si la section est absente."""
    parametres = configuration.contraintes.secours
    if parametres is not None:
        return parametres.mois_hiver
    return ParametresSecours.model_fields["mois_hiver"].get_default(call_default_factory=True)


def _consommations_semaine(
    connexion: sqlite3.Connection, semaine: int
) -> tuple[int, dict[str, float]]:
    """Consommations d'une semaine ; la semaine 53, souvent absente, se replie sur la 52."""
    consommations = depot.lire_consommations_semaine(connexion, semaine)
    if not consommations and semaine > DERNIERE_SEMAINE_ORDINAIRE:
        semaine = DERNIERE_SEMAINE_ORDINAIRE
        consommations = depot.lire_consommations_semaine(connexion, semaine)
    return semaine, consommations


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
