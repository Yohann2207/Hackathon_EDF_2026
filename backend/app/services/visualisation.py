"""Données du tableau de bord et qualification des événements importés."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from itertools import pairwise

from backend.app.db import depot
from backend.app.models.api import DonneesVisualisation, EvenementVisualisation, PlageHorsService
from backend.app.models.config import Configuration
from backend.app.models.domaine import PeriodeEtat, Source
from backend.app.services.chronologie import evenements_entre, instants_de_changement
from backend.app.services.etat import etat_a, source_observee


def plages_hors_service(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    debut: datetime,
    fin: datetime,
    maintenant: datetime,
) -> list[PlageHorsService]:
    """Reconstitue les intervalles hors service avec le même état que la carte."""
    par_ligne: dict[str, list[PeriodeEtat]] = defaultdict(list)
    for periode in depot.lire_periodes_chevauchant(connexion, debut, fin):
        par_ligne[periode.ligne_id].append(periode)
    bornes_couverture = {
        borne
        for plages in (configuration.application.temps.couverture_reference or {}).values()
        for plage in plages
        for borne in (plage.debut, plage.fin)
        if debut < borne < fin
    }

    resultat = []
    for ligne in configuration.reseau.lignes:
        periodes = par_ligne[ligne.id]
        if not periodes and configuration.etats.est_en_service(configuration.etats.etat_par_defaut):
            continue
        bornes = set(instants_de_changement(periodes, debut, fin, maintenant))
        bornes.update(bornes_couverture)
        plages_ligne: list[PlageHorsService] = []
        for courant, suivant in pairwise([*sorted(bornes), fin]):
            source = source_observee(courant, maintenant, configuration)
            if source is None:
                continue
            (etat,) = etat_a(
                courant,
                lignes=[ligne],
                periodes=periodes,
                etats=configuration.etats,
                maintenant=maintenant,
                source_reference=source,
            )
            if etat.en_service:
                continue
            if plages_ligne and plages_ligne[-1].fin == courant:
                plages_ligne[-1] = plages_ligne[-1].model_copy(update={"fin": suivant})
            else:
                plages_ligne.append(PlageHorsService(ligne_id=ligne.id, debut=courant, fin=suivant))
        resultat.extend(plages_ligne)
    return resultat


def donnees_visualisation(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    debut: datetime,
    fin: datetime,
    maintenant: datetime,
) -> DonneesVisualisation:
    """Expose les profils hebdomadaires et conserve le sens des données EDF.

    Une indisponibilité historique du classeur ne renseigne pas sa cause. En
    prévisionnel, ces périodes proviennent du programme de travaux.
    """
    reference_edf = configuration.application.temps.couverture_reference is not None
    etats_consignes = {configuration.etats.etat_hors_service_simule}
    if reference_edf:
        etats_consignes.add(configuration.imports.reference_edf.etat_indisponible)

    evenements = []
    # L'état historique reste applicable à la seconde « maintenant » incluse.
    bascule = maintenant + timedelta(seconds=1)
    for periode in evenements_entre(connexion, configuration, debut, fin, bascule):
        if periode.ligne_id not in configuration.reseau.lignes_par_id:
            continue
        if periode.etat in etats_consignes:
            categorie = (
                "indisponibilite"
                if reference_edf and periode.source == Source.HISTORIQUE
                else "consignation"
            )
        else:
            categorie = "etat_special"
        evenements.append(EvenementVisualisation(**periode.model_dump(), categorie=categorie))

    return DonneesVisualisation(
        consommations=[
            mesure
            for mesure in depot.lire_consommations(connexion)
            if mesure.poste_id in configuration.reseau.postes_par_id
        ],
        evenements=evenements,
        plages_hors_service=plages_hors_service(connexion, configuration, debut, fin, maintenant),
    )
