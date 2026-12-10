"""Simulation de consignations : « et si ces lignes étaient hors service ? »

La simulation part de la situation réelle (historique ou prévisionnelle) à un
instant, y applique des mises hors service ou des remises en service virtuelles,
puis recalcule contraintes et risques N-1. Rien n'est enregistré en base.

Pour simuler la perte d'un second ouvrage après une consignation, il suffit de
citer les deux lignes dans ``hors_service``.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Collection, Sequence
from datetime import datetime

from backend.app.db import depot
from backend.app.models.config import ConfigEtats, Configuration
from backend.app.models.domaine import EtatLigne, EtatReseau, Source
from backend.app.services.etat import composer_etat_reseau, etats_lus_en_base, source_observee
from backend.app.services.secours import contexte_secours

ANNOTATION_HORS_SERVICE = "Mise hors service simulée"
ANNOTATION_EN_SERVICE = "Remise en service simulée"


class ErreurSimulation(ValueError):
    """Scénario incohérent : ligne inconnue, ou citée à la fois hors service et en service."""


def appliquer_scenario(
    etats_lignes: Sequence[EtatLigne],
    configuration: Configuration,
    *,
    hors_service: Collection[str] = (),
    en_service: Collection[str] = (),
) -> list[EtatLigne]:
    """Remplace l'état des lignes citées par un état simulé (fonction pure)."""
    hors_service, en_service = set(hors_service), set(en_service)
    if inconnues := (hors_service | en_service) - configuration.reseau.lignes_par_id.keys():
        raise ErreurSimulation(f"Lignes inconnues : {', '.join(sorted(inconnues))}.")
    if contradictoires := hors_service & en_service:
        raise ErreurSimulation(
            f"Lignes à la fois hors service et en service : {', '.join(sorted(contradictoires))}."
        )

    etats = configuration.etats
    resultat: list[EtatLigne] = []
    for etat in etats_lignes:
        if etat.ligne_id in hors_service:
            etat = _etat_simule(etat.ligne_id, etats.etat_hors_service_simule, etats)
        elif etat.ligne_id in en_service:
            etat = _etat_simule(etat.ligne_id, etats.etat_par_defaut, etats)
        resultat.append(etat)
    return resultat


def _etat_simule(ligne_id: str, etat: str, etats: ConfigEtats) -> EtatLigne:
    en_service = etats.est_en_service(etat)
    return EtatLigne(
        ligne_id=ligne_id,
        etat=etat,
        en_service=en_service,
        source=Source.SIMULATION,
        annotation=ANNOTATION_EN_SERVICE if en_service else ANNOTATION_HORS_SERVICE,
    )


def simuler(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    instant: datetime,
    maintenant: datetime,
    *,
    hors_service: Collection[str] = (),
    en_service: Collection[str] = (),
) -> EtatReseau:
    """Situation du réseau à l'instant, après application du scénario.

    Raises:
        ErreurSimulation: scénario incohérent.
    """
    if source_observee(instant, maintenant, configuration) is None:
        raise ErreurSimulation("Aucune donnée d'état à cet instant.")
    reels = etats_lus_en_base(connexion, configuration, instant, maintenant)
    simules = appliquer_scenario(
        reels, configuration, hors_service=hors_service, en_service=en_service
    )
    return composer_etat_reseau(
        instant,
        maintenant,
        simules,
        configuration,
        textes=depot.lire_contraintes_texte(connexion),
        secours=contexte_secours(connexion, configuration, instant),
        simulation=bool(hors_service or en_service),
    )
