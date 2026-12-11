"""Santé du réseau : pénalité (et score de 0 à 100) d'une situation.

Même formule que la jauge de l'onglet Visualisation (``frontend/src/lib/sante.ts``) : on part
de 100 et on retire les pénalités de ``application.yaml › sante_reseau`` pour chaque anomalie
(poste hors tension, risque N-1, secours insuffisant, ligne indisponible). Ce module sert à
comparer des situations côté serveur, notamment pour la planification des travaux.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.models.config import ParametresSanteReseau
from backend.app.models.domaine import EtatReseau


@dataclass(frozen=True)
class SanteSituation:
    """Résultat détaillé de l'évaluation d'une situation."""

    penalite: float
    postes_hors_tension: int
    risques_n1: int
    secours_insuffisants: int
    lignes_indisponibles: int

    @property
    def score(self) -> int:
        """Score entier de 0 (très dégradé) à 100 (aucune anomalie)."""
        return max(0, min(100, round(100 - self.penalite)))


def evaluer_sante(etat: EtatReseau, parametres: ParametresSanteReseau) -> SanteSituation:
    """Compte les anomalies de la situation et en déduit la pénalité totale."""
    hors_tension = {
        poste for c in etat.contraintes if c.id.startswith("TOPO-HT-") for poste in c.postes
    }
    secours = {poste for c in etat.contraintes if c.origine == "secours" for poste in c.postes}
    risques = len(etat.risques_n1) if etat.analyse_n1_disponible else 0
    indisponibles = sum(1 for ligne in etat.lignes if not ligne.en_service)
    penalite = (
        len(hors_tension) * parametres.penalite_poste_hors_tension
        + len(secours) * parametres.penalite_secours_insuffisant
        + risques * parametres.penalite_risque_n1
        + indisponibles * parametres.penalite_ligne_indisponible
    )
    return SanteSituation(
        penalite=penalite,
        postes_hors_tension=len(hors_tension),
        risques_n1=risques,
        secours_insuffisants=len(secours),
        lignes_indisponibles=indisponibles,
    )
