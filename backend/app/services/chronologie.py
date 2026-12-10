"""Chronologie : événements (périodes hors état normal) et contraintes sur un intervalle.

Utilisée par la frise temporelle (marqueurs des travaux) et par le rapport Word
d'une journée. Applique la même règle que :mod:`etat` : l'historique fait foi
jusqu'à « maintenant », le prévisionnel ensuite.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import datetime, timedelta

from backend.app.db import depot
from backend.app.models.config import Configuration
from backend.app.models.domaine import Contrainte, FenetreContrainte, PeriodeEtat, Source
from backend.app.services.etat import composer_etat_reseau, etat_a
from backend.app.services.secours import contexte_secours

#: Résolution temporelle de l'application (les dates sont stockées à la seconde).
_RESOLUTION = timedelta(seconds=1)


def partie_visible(periode: PeriodeEtat, maintenant: datetime) -> PeriodeEtat | None:
    """Partie d'une période qui fait foi (historique : avant maintenant ; prévisionnel : après).

    Une période historique en cours (sans fin) est arrêtée à « maintenant ».
    Renvoie None si aucune partie de la période ne fait foi.
    """
    if periode.source == Source.HISTORIQUE:
        fin = maintenant if periode.fin is None else min(periode.fin, maintenant)
        if fin <= periode.debut:
            return None
        return periode.model_copy(update={"fin": fin})

    if periode.fin is not None and periode.fin <= maintenant:
        return None
    return periode.model_copy(update={"debut": max(periode.debut, maintenant)})


def _intersecte(periode: PeriodeEtat, debut: datetime, fin: datetime) -> bool:
    return periode.debut < fin and (periode.fin is None or periode.fin > debut)


def evenements_entre(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    debut: datetime,
    fin: datetime,
    maintenant: datetime,
) -> list[PeriodeEtat]:
    """Périodes hors état par défaut qui font foi pendant ``[debut, fin[``, triées par date.

    Les dates des périodes ne sont pas tronquées aux bornes demandées : une
    consignation commencée la veille garde sa vraie date de début.
    """
    evenements = []
    for periode in depot.lire_periodes_chevauchant(connexion, debut, fin):
        if periode.etat == configuration.etats.etat_par_defaut:
            continue
        visible = partie_visible(periode, maintenant)
        if visible is not None and _intersecte(visible, debut, fin):
            evenements.append(visible)
    return sorted(evenements, key=lambda p: (p.debut, p.ligne_id))


def instants_de_changement(
    periodes: Iterable[PeriodeEtat], debut: datetime, fin: datetime, maintenant: datetime
) -> list[datetime]:
    """Instants de ``[debut, fin[`` où l'état d'une ligne peut changer.

    L'état du réseau est constant entre deux instants consécutifs de cette liste.
    """
    instants = {debut}
    for periode in periodes:
        for borne in (periode.debut, periode.fin):
            if borne is not None and debut < borne < fin:
                instants.add(borne)
    bascule = maintenant + _RESOLUTION  # passage de l'historique au prévisionnel
    if debut < bascule < fin:
        instants.add(bascule)
    return sorted(instants)


def fenetres_contraintes(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    debut: datetime,
    fin: datetime,
    maintenant: datetime,
) -> list[FenetreContrainte]:
    """Contraintes actives pendant ``[debut, fin[``, avec leurs intervalles d'activité."""
    periodes = depot.lire_periodes_chevauchant(connexion, debut, fin)
    textes = depot.lire_contraintes_texte(connexion)
    ouvertes: dict[str, tuple[Contrainte, datetime]] = {}
    fenetres: list[FenetreContrainte] = []

    for instant in instants_de_changement(periodes, debut, fin, maintenant):
        lignes = etat_a(
            instant,
            lignes=configuration.reseau.lignes,
            periodes=periodes,
            etats=configuration.etats,
            maintenant=maintenant,
        )
        situation = composer_etat_reseau(
            instant,
            maintenant,
            lignes,
            configuration,
            textes=textes,
            secours=contexte_secours(connexion, configuration, instant),
        )
        actives = {c.id: c for c in situation.contraintes}
        for identifiant in [i for i in ouvertes if i not in actives]:
            contrainte, depuis = ouvertes.pop(identifiant)
            fenetres.append(FenetreContrainte(contrainte=contrainte, debut=depuis, fin=instant))
        for identifiant, contrainte in actives.items():
            ouvertes.setdefault(identifiant, (contrainte, instant))

    fenetres += [
        FenetreContrainte(contrainte=contrainte, debut=depuis, fin=fin)
        for contrainte, depuis in ouvertes.values()
    ]
    rang = configuration.contraintes.rang
    return sorted(fenetres, key=lambda f: (f.debut, -rang(f.contrainte.gravite), f.contrainte.id))
