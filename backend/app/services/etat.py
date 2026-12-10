"""Service « état du réseau à l'instant t ».

Règle de résolution, identique pour le passé et le futur :

1. l'instant « maintenant » sépare les deux sources : pour ``t <= maintenant`` on
   lit l'historique (le réalisé), pour ``t > maintenant`` le prévisionnel
   (programme des travaux importé) ;
2. pour chaque ligne, on retient la période de cette source qui contient ``t`` ;
   si plusieurs périodes se chevauchent, la plus récente (début le plus tardif)
   l'emporte ;
3. sans période, la ligne est dans l'état par défaut de ``config/etats.yaml``.

:func:`etat_a` applique cette règle sans accès à la base (testable seule) ;
:func:`etat_reseau_a` lit les périodes en base et ajoute les contraintes.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from datetime import datetime

from backend.app.db import depot
from backend.app.models.config import ConfigEtats, Configuration, Ligne
from backend.app.models.domaine import EtatLigne, EtatReseau, PeriodeEtat, Source, SourcePeriode
from backend.app.services.analyse_n1 import analyser_n1, ordonner_postes, risques_n1
from backend.app.services.contraintes import TextesParLigne, evaluer_contraintes
from backend.app.services.secours import ContexteSecours, contexte_secours


def source_pour(instant: datetime, maintenant: datetime) -> SourcePeriode:
    """Source qui fait foi : historique jusqu'à maintenant inclus, prévisionnel ensuite."""
    return Source.HISTORIQUE if instant <= maintenant else Source.PREVISIONNEL


def etat_a(
    instant: datetime,
    *,
    lignes: Sequence[Ligne],
    periodes: Iterable[PeriodeEtat],
    etats: ConfigEtats,
    maintenant: datetime,
) -> list[EtatLigne]:
    """État de chaque ligne à l'instant donné (fonction pure, sans accès à la base).

    Args:
        instant: instant observé (heure locale sans fuseau).
        lignes: lignes du réseau, dans l'ordre souhaité pour le résultat.
        periodes: périodes candidates (il suffit de fournir celles qui contiennent l'instant).
        etats: configuration des états (état par défaut, lignes en service).
        maintenant: frontière entre historique et prévisionnel.
    """
    source = source_pour(instant, maintenant)
    retenues: dict[str, PeriodeEtat] = {}
    for periode in periodes:
        if periode.source != source or not periode.contient(instant):
            continue
        deja_retenue = retenues.get(periode.ligne_id)
        if deja_retenue is None or periode.debut > deja_retenue.debut:
            retenues[periode.ligne_id] = periode
    return [_etat_ligne(ligne.id, retenues.get(ligne.id), etats) for ligne in lignes]


def _etat_ligne(ligne_id: str, periode: PeriodeEtat | None, etats: ConfigEtats) -> EtatLigne:
    if periode is None:
        return EtatLigne(
            ligne_id=ligne_id,
            etat=etats.etat_par_defaut,
            en_service=etats.est_en_service(etats.etat_par_defaut),
            source=Source.DEFAUT,
        )
    return EtatLigne(
        ligne_id=ligne_id,
        etat=periode.etat,
        en_service=etats.est_en_service(periode.etat),
        source=periode.source,
        annotation=periode.annotation,
        reference=periode.reference,
        debut=periode.debut,
        fin=periode.fin,
    )


def composer_etat_reseau(
    instant: datetime,
    maintenant: datetime,
    lignes: list[EtatLigne],
    configuration: Configuration,
    *,
    textes: TextesParLigne | None = None,
    secours: ContexteSecours | None = None,
    simulation: bool = False,
) -> EtatReseau:
    """Assemble la situation du réseau : états fournis, contraintes, risques N-1 et secours.

    Args:
        textes: contraintes textuelles importées, par ligne.
        secours: consommations et saison de l'instant (bilans de secours), si disponibles.
        simulation: la situation comporte-t-elle des états simulés ?
    """
    reseau = configuration.reseau
    analyse = analyser_n1({etat.ligne_id: etat for etat in lignes}, reseau)
    hors_tension = ordonner_postes(analyse.hors_tension, reseau)
    bilans = secours.bilans(hors_tension, reseau) if secours else []
    return EtatReseau(
        instant=instant,
        maintenant=maintenant,
        temporalite=source_pour(instant, maintenant),
        simulation=simulation,
        lignes=lignes,
        contraintes=evaluer_contraintes(lignes, configuration, analyse, textes, bilans),
        risques_n1=risques_n1(analyse, reseau, secours),
        secours=bilans,
    )


def etats_lus_en_base(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    instant: datetime,
    maintenant: datetime,
) -> list[EtatLigne]:
    """État de chaque ligne à l'instant, d'après les périodes enregistrées en base."""
    return etat_a(
        instant,
        lignes=configuration.reseau.lignes,
        periodes=depot.lire_periodes_contenant(connexion, instant),
        etats=configuration.etats,
        maintenant=maintenant,
    )


def etat_reseau_a(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    instant: datetime,
    maintenant: datetime,
) -> EtatReseau:
    """Situation complète du réseau à un instant : lignes, contraintes et risques N-1."""
    return composer_etat_reseau(
        instant,
        maintenant,
        etats_lus_en_base(connexion, configuration, instant, maintenant),
        configuration,
        textes=depot.lire_contraintes_texte(connexion),
        secours=contexte_secours(connexion, configuration, instant),
    )
