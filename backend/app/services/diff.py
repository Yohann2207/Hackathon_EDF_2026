"""Comparaison de deux situations du réseau (mode « comparaison » de l'interface)."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from backend.app.models.config import Configuration
from backend.app.models.domaine import ChangementLigne, DiffReseau, EtatReseau
from backend.app.services.etat import etat_reseau_a


def comparer(avant: EtatReseau, apres: EtatReseau) -> DiffReseau:
    """Lignes dont l'état ou l'annotation change, et contraintes qui apparaissent ou disparaissent.

    Les contraintes sont comparées par identifiant : une même règle déclenchée aux
    deux instants est « maintenue », même si sa cause a changé entre-temps.
    """
    if avant.temporalite is None or apres.temporalite is None:
        return DiffReseau(
            t1=avant.instant,
            t2=apres.instant,
            donnees_disponibles=False,
            changements=[],
            contraintes_apparues=[],
            contraintes_disparues=[],
            nb_contraintes_maintenues=0,
        )

    etats_avant = {etat.ligne_id: etat for etat in avant.lignes}
    changements: list[ChangementLigne] = []
    ajoutees: list[str] = []
    for etat_apres in apres.lignes:
        etat_avant = etats_avant.get(etat_apres.ligne_id)
        if etat_avant is None:  # ligne simulée, absente du réseau réel
            ajoutees.append(etat_apres.ligne_id)
            continue
        etat_modifie = etat_avant.etat != etat_apres.etat
        annotation_modifiee = etat_avant.annotation != etat_apres.annotation
        if etat_modifie or annotation_modifiee:
            changements.append(
                ChangementLigne(
                    ligne_id=etat_apres.ligne_id,
                    avant=etat_avant,
                    apres=etat_apres,
                    etat_modifie=etat_modifie,
                    annotation_modifiee=annotation_modifiee,
                )
            )

    ids_avant = {c.id for c in avant.contraintes}
    ids_apres = {c.id for c in apres.contraintes}
    return DiffReseau(
        t1=avant.instant,
        t2=apres.instant,
        changements=changements,
        contraintes_apparues=[c for c in apres.contraintes if c.id not in ids_avant],
        contraintes_disparues=[c for c in avant.contraintes if c.id not in ids_apres],
        nb_contraintes_maintenues=len(ids_avant & ids_apres),
        lignes_ajoutees=ajoutees,
    )


def diff(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    t1: datetime,
    t2: datetime,
    maintenant: datetime,
) -> DiffReseau:
    """Différences entre la situation à ``t1`` et celle à ``t2``."""
    return comparer(
        etat_reseau_a(connexion, configuration, t1, maintenant),
        etat_reseau_a(connexion, configuration, t2, maintenant),
    )
