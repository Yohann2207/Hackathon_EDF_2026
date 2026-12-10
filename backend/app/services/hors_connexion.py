"""Préparation d'une copie de consultation à partir des calculs du serveur."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from backend.app.db import depot
from backend.app.models.api import ConfigPublique, CopieHorsConnexion, SerieTransitsLocale
from backend.app.models.config import Configuration
from backend.app.models.domaine import EtatReseau, Reseau
from backend.app.services.chronologie import evenements_entre, instants_de_changement
from backend.app.services.etat import composer_etat_reseau, etats_pour_configuration
from backend.app.services.schema_poste import construire_schema_poste
from backend.app.services.secours import contexte_secours
from backend.app.services.visualisation import donnees_visualisation

MAX_ANNEES_COPIE = 5


def _bornes_copie(config: ConfigPublique) -> tuple[datetime, datetime]:
    """Années présentes dans le jeu de données, avec une borne de taille."""
    dates = [
        config.periodes.debut,
        config.periodes.fin,
        config.transits.debut,
        config.transits.fin,
    ]
    for plages in (config.couverture_reference or {}).values():
        for plage in plages:
            dates.extend((plage.debut, plage.fin - timedelta(seconds=1)))
    annees = [date.year for date in dates if date is not None] or [config.maintenant.year]
    derniere = min(max(annees), 9998)
    premiere = min(derniere, max(min(annees), derniere - MAX_ANNEES_COPIE + 1))
    return datetime(premiere, 1, 1), datetime(derniere + 1, 1, 1)


def _situations(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    debut: datetime,
    fin: datetime,
    maintenant: datetime,
) -> list[EtatReseau]:
    periodes = depot.lire_periodes_chevauchant(connexion, debut, fin)
    bornes = set(instants_de_changement(periodes, debut, fin, maintenant))
    for plages in (configuration.application.temps.couverture_reference or {}).values():
        bornes.update(
            borne for plage in plages for borne in (plage.debut, plage.fin) if debut < borne < fin
        )
    # Les bilans de secours changent au début d'une semaine ISO ou d'un mois.
    jour = debut + timedelta(days=1)
    while jour < fin:
        if jour.weekday() == 0 or jour.day == 1:
            bornes.add(jour)
        jour += timedelta(days=1)
    textes = depot.lire_contraintes_texte(connexion)
    situations: list[EtatReseau] = []
    for instant in sorted(bornes):
        situation = composer_etat_reseau(
            instant,
            maintenant,
            etats_pour_configuration(periodes, configuration, instant, maintenant),
            configuration,
            textes=textes,
            secours=contexte_secours(connexion, configuration, instant),
        )
        if not situations or situations[-1].model_copy(update={"instant": instant}) != situation:
            situations.append(situation)
    return situations


def construire_copie(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    config: ConfigPublique,
    reseau: Reseau,
) -> CopieHorsConnexion:
    debut, fin = _bornes_copie(config)
    situations = _situations(connexion, configuration, debut, fin, config.maintenant)
    validite = timedelta(minutes=configuration.application.transits.validite_minutes)
    lignes = configuration.reseau.lignes_par_id
    transits: dict[str, SerieTransitsLocale] = {}
    debut_transits = debut - min(validite, debut - datetime.min)
    for mesure in depot.parcourir_transits(connexion, debut_transits, fin):
        if mesure.ligne_id not in lignes:
            continue
        serie = transits.get(mesure.ligne_id)
        if serie is None:
            serie = transits[mesure.ligne_id] = SerieTransitsLocale(secondes=[], puissances_mw=[])
        serie.secondes.append(int(mesure.horodatage.replace(tzinfo=UTC).timestamp()))
        serie.puissances_mw.append(mesure.valeur_mw)

    return CopieHorsConnexion(
        generee_le=datetime.now(UTC),
        debut=debut,
        fin=fin,
        config=config,
        reseau=reseau,
        situations=situations,
        evenements=evenements_entre(connexion, configuration, debut, fin, config.maintenant),
        visualisation=donnees_visualisation(
            connexion, configuration, debut, fin, config.maintenant
        ),
        schemas={
            poste.id: construire_schema_poste(poste.id, configuration, situations[0])
            for poste in reseau.postes
        },
        transits=transits,
        validite_transits_secondes=int(validite.total_seconds()),
    )
