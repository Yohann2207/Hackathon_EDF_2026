"""Planification assistée des travaux : où placer une consignation pour risquer le moins ?

On choisit des lignes à consigner, une durée et une fenêtre de dates. Pour chaque journée de
la fenêtre, on compare la situation du réseau avec et sans ces consignations (à une heure
d'échantillon fixe, ``application.yaml › planification``) : la différence de pénalité de santé
(``sante_reseau``) est le *surcoût de risque* de la journée. Le créneau proposé est la suite de
jours consécutifs, de la durée voulue, dont le surcoût cumulé est le plus faible.

La situation de départ de chaque jour inclut les autres travaux déjà programmés : un créneau
qui s'empile sur un autre chantier critique est donc pénalisé. Les créneaux où la règle
« ne pas isoler une source » interdit la consignation, ou sans donnée, sont écartés.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date, datetime, timedelta

from backend.app.models.config import Configuration
from backend.app.models.domaine import CreneauTravaux, JourPlanification, PlanTravaux
from backend.app.services.etat import etat_reseau_a, source_observee
from backend.app.services.sante import SanteSituation, evaluer_sante
from backend.app.services.simulation import ErreurSimulation, simuler


def _evaluer_jour(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    maintenant: datetime,
    jour: date,
    lignes: Sequence[str],
) -> tuple[JourPlanification, SanteSituation | None]:
    """Situation d'une journée avec et sans les travaux ; ``None`` si elle n'est pas évaluable."""
    instant = datetime.combine(jour, configuration.application.planification.heure_echantillon)
    if source_observee(instant, maintenant, configuration) is None:
        motif = "Aucune donnée d'état ce jour-là."
        return JourPlanification(jour=jour, evaluable=False, motif=motif), None
    sante = configuration.application.sante_reseau
    try:
        avec = simuler(connexion, configuration, instant, maintenant, hors_service=lignes)
    except ErreurSimulation as erreur:
        # Règle d'exploitation : la consignation isolerait une source ce jour-là.
        return JourPlanification(jour=jour, evaluable=True, interdit=True, motif=str(erreur)), None
    sans = etat_reseau_a(connexion, configuration, instant, maintenant)
    situation_avec = evaluer_sante(avec, sante)
    situation_sans = evaluer_sante(sans, sante)
    return (
        JourPlanification(
            jour=jour,
            evaluable=True,
            surcout=round(situation_avec.penalite - situation_sans.penalite, 2),
            score_avec_travaux=situation_avec.score,
            risques_n1=situation_avec.risques_n1,
            postes_hors_tension=situation_avec.postes_hors_tension,
        ),
        situation_avec,
    )


def _creneau(jours: Sequence[JourPlanification]) -> CreneauTravaux:
    """Résumé d'une suite de jours (tous évaluables et autorisés)."""
    return CreneauTravaux(
        debut=jours[0].jour,
        fin=jours[-1].jour,
        surcout_total=round(sum(j.surcout for j in jours), 2),
        score_pire_jour=min(j.score_avec_travaux or 0 for j in jours),
        risques_n1_max=max(j.risques_n1 for j in jours),
        postes_hors_tension_max=max(j.postes_hors_tension for j in jours),
    )


def classer_creneaux(
    jours: Sequence[JourPlanification], duree_jours: int, maximum: int
) -> tuple[list[CreneauTravaux], float]:
    """Créneaux possibles (suites de ``duree_jours`` jours valides), les moins risqués d'abord.

    Fonction pure. À surcoût égal, le créneau le plus précoce passe en premier. Renvoie aussi le
    surcoût du pire créneau possible, pour graduer l'affichage.
    """
    possibles: list[CreneauTravaux] = []
    for debut in range(len(jours) - duree_jours + 1):
        fenetre = jours[debut : debut + duree_jours]
        if all(j.evaluable and not j.interdit for j in fenetre):
            possibles.append(_creneau(fenetre))
    possibles.sort(key=lambda c: (c.surcout_total, c.debut))
    pire = max((c.surcout_total for c in possibles), default=0.0)
    return possibles[:maximum], pire


def planifier(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    maintenant: datetime,
    lignes: Sequence[str],
    duree_jours: int,
    debut: date,
    fin: date,
) -> PlanTravaux:
    """Évalue chaque journée de [debut, fin] puis classe les créneaux de ``duree_jours`` jours.

    Raises:
        ErreurSimulation: ligne inconnue, durée ou fenêtre hors des bornes de la configuration.
    """
    parametres = configuration.application.planification
    uniques = list(dict.fromkeys(lignes))
    if inconnues := [i for i in uniques if i not in configuration.reseau.lignes_par_id]:
        raise ErreurSimulation(f"Lignes inconnues : {', '.join(sorted(inconnues))}.")
    if len(uniques) > parametres.lignes_max:
        raise ErreurSimulation(f"Au plus {parametres.lignes_max} lignes à la fois.")
    if duree_jours > parametres.duree_max_jours:
        raise ErreurSimulation(f"Durée maximale des travaux : {parametres.duree_max_jours} jours.")
    largeur = (fin - debut).days + 1
    if largeur < duree_jours:
        raise ErreurSimulation("La fenêtre de recherche est plus courte que les travaux.")
    if largeur > parametres.horizon_max_jours:
        raise ErreurSimulation(f"Fenêtre limitée à {parametres.horizon_max_jours} jours.")

    jours = [
        _evaluer_jour(connexion, configuration, maintenant, debut + timedelta(days=k), uniques)[0]
        for k in range(largeur)
    ]
    creneaux, pire = classer_creneaux(jours, duree_jours, parametres.creneaux_max)
    return PlanTravaux(
        lignes=uniques,
        duree_jours=duree_jours,
        debut=debut,
        fin=fin,
        jours=jours,
        creneaux=creneaux,
        pire_surcout=pire,
    )
