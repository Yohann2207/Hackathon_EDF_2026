"""Données de la vue 3D : relief de l'île, postes (intensité lumineuse) et lignes (sens du courant).

* **Relief** : grille d'altitudes IGN (``opendata.yaml › fichiers.relief``), convertie dans le
  repère du schéma grâce à la projection mémorisée à l'import (réseau géolocalisé seulement).
* **Puissance d'un poste** : pour une source, la puissance qu'elle injecte sur ses lignes
  (transits sortants) ; pour un poste consommateur, sa consommation de référence de la
  semaine, à défaut les transits qu'il reçoit.
* **Sens du courant** : signe du transit de chaque ligne (positif de poste_a vers poste_b).
  Sans mesure à l'instant (prévisionnel), on reprend le même jour et la même heure de la
  dernière année mesurée, et la réponse le signale.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.app.db import depot
from backend.app.models.api import ScenarioSauvegarde
from backend.app.models.config import Configuration, ProjectionCarte
from backend.app.models.domaine import Carte3D, Ligne3D, Orthophoto3D, Poste3D, Relief3D
from backend.app.services.analyse_n1 import analyser_n1
from backend.app.services.etat import etats_lus_en_base, source_observee
from backend.app.services.secours import semaine_de
from backend.app.services.simulation import etendre_reseau, simuler
from backend.app.services.transits import transits_a

#: Adresse de l'orthophoto servie par l'API (routes_opendata.py).
URL_ORTHOPHOTO = "/api/opendata/orthophoto"

#: Mètres par degré de latitude (sphère terrestre moyenne).
METRES_PAR_DEGRE = 111_195.0


@lru_cache(maxsize=2)
def _grille(chemin: Path) -> dict[str, Any]:
    return json.loads(chemin.read_text(encoding="utf-8"))


def relief(configuration: Configuration) -> Relief3D | None:
    """Grille d'altitudes dans le repère du schéma, ou None (pas de projection ni de fichier)."""
    projection: ProjectionCarte | None = configuration.reseau.projection
    chemin = configuration.opendata.fichiers.relief
    if projection is None or chemin is None or not chemin.is_file():
        return None
    grille = _grille(chemin)
    pas = grille["pas_degres"]
    x_min, y_min = projection.projeter(grille["longitude_min"], grille["latitude_max"])
    return Relief3D(
        x_min=x_min,
        y_min=y_min,
        pas_x=pas * projection.correction * projection.echelle,
        pas_y=pas * projection.echelle,
        nx=grille["nx"],
        ny=grille["ny"],
        altitudes_m=grille["altitudes_m"],
        unites_par_metre=projection.echelle / METRES_PAR_DEGRE,
        attribution=grille.get("attribution", "IGN"),
        orthophoto=_orthophoto(configuration, projection, grille.get("emprise_orthophoto")),
    )


def _orthophoto(
    configuration: Configuration, projection: ProjectionCarte, emprise: list[float] | None
) -> Orthophoto3D | None:
    """Emprise de l'orthophoto sur le schéma (None si l'image ou son emprise manque)."""
    chemin = configuration.opendata.fichiers.orthophoto
    if emprise is None or chemin is None or not chemin.is_file():
        return None
    lon_min, lat_min, lon_max, lat_max = emprise
    x_min, y_min = projection.projeter(lon_min, lat_max)
    x_max, y_max = projection.projeter(lon_max, lat_min)
    return Orthophoto3D(url=URL_ORTHOPHOTO, x_min=x_min, y_min=y_min, x_max=x_max, y_max=y_max)


def _transits(
    connexion: sqlite3.Connection, configuration: Configuration, instant: datetime
) -> tuple[dict[str, float], datetime | None]:
    """Transits à l'instant ; sinon ceux du même jour et de la même heure de la dernière
    année mesurée (renvoyée en second)."""
    mesures = {
        t.ligne_id: t.valeur_mw for t in transits_a(connexion, configuration, instant).transits
    }
    if mesures:
        return mesures, None
    _, fin = depot.lire_bornes_transits(connexion)
    if fin is None:
        return {}, None
    for annee in range(fin.year, fin.year - 3, -1):
        try:
            reference = instant.replace(year=annee)
        except ValueError:  # 29 février
            continue
        if reference > fin:
            continue
        mesures = {
            t.ligne_id: t.valeur_mw
            for t in transits_a(connexion, configuration, reference).transits
        }
        if mesures:
            return mesures, reference
    return {}, None


def carte3d(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    instant: datetime,
    maintenant: datetime,
    scenario: ScenarioSauvegarde | None = None,
) -> Carte3D:
    """Relief, postes et lignes de la vue 3D à l'instant, ou d'une simulation sauvegardée.

    Pour une simulation, la situation est recalculée à l'instant du scénario, sur le réseau
    complété de ses ouvrages ajoutés (marqués ``simule``). Les lignes ajoutées n'ont pas de
    transit mesuré ; les postes ajoutés prennent la consommation saisie à leur pose.

    Raises:
        ErreurSimulation: la simulation n'est plus valide (données réimportées entre-temps).
    """
    reseau = configuration.reseau
    ajoutes: set[str] = set()
    consommations_saisies: dict[str, float] = {}
    if scenario is not None:
        contenu = scenario.scenario
        instant = scenario.instant
        reseau = etendre_reseau(reseau, contenu.postes_ajoutes, contenu.lignes_ajoutees)
        etats = simuler(
            connexion,
            configuration,
            instant,
            maintenant,
            hors_service=contenu.lignes_hors_service,
            en_service=contenu.lignes_en_service,
            lignes_sinistrees=contenu.lignes_sinistrees,
            postes_ajoutes=contenu.postes_ajoutes,
            lignes_ajoutees=contenu.lignes_ajoutees,
            relief=lambda _a, _b: None,  # pas d'appel à l'IGN : le coût n'est pas affiché ici
        ).lignes
        ajoutes = {p.id for p in contenu.postes_ajoutes} | {
            ligne.id for ligne in contenu.lignes_ajoutees
        }
        consommations_saisies = {
            p.id: p.consommation_mw for p in contenu.postes_ajoutes if p.consommation_mw is not None
        }
    else:
        etats = (
            etats_lus_en_base(connexion, configuration, instant, maintenant)
            if source_observee(instant, maintenant, configuration) is not None
            else []
        )
    par_ligne = {e.ligne_id: e for e in etats}
    hors_tension = analyser_n1(par_ligne, reseau).hors_tension if etats else frozenset()
    transits, reference = _transits(connexion, configuration, instant)
    consommations = {
        **depot.lire_consommations_semaine(connexion, min(semaine_de(instant), 52)),
        **consommations_saisies,
    }

    lignes = []
    injecte: dict[str, float] = {}
    recu: dict[str, float] = {}
    for ligne in reseau.lignes:
        etat = par_ligne.get(ligne.id)
        en_service = etat.en_service if etat else True
        transit = transits.get(ligne.id) if en_service else None
        if transit is not None:
            depart, arrivee = (
                (ligne.poste_a, ligne.poste_b) if transit >= 0 else (ligne.poste_b, ligne.poste_a)
            )
            injecte[depart] = injecte.get(depart, 0.0) + abs(transit)
            recu[arrivee] = recu.get(arrivee, 0.0) + abs(transit)
        nom_etat = etat.etat if etat else configuration.etats.etat_par_defaut
        lignes.append(
            Ligne3D(
                id=ligne.id,
                poste_a=ligne.poste_a,
                poste_b=ligne.poste_b,
                en_service=en_service,
                couleur=configuration.etats.definition(nom_etat).style.couleur,
                transit_mw=round(transit, 1) if transit is not None else None,
                simule=ligne.id in ajoutes,
            )
        )

    postes = []
    for poste in reseau.postes:
        if poste.x is None or poste.y is None:
            continue
        source = poste.id in reseau.ids_sources
        if source:
            puissance = injecte.get(poste.id)
        else:
            puissance = consommations.get(poste.id) or recu.get(poste.id)
        postes.append(
            Poste3D(
                id=poste.id,
                nom=poste.nom,
                x=poste.x,
                y=poste.y,
                source=source,
                alimente=poste.id not in hors_tension,
                puissance_mw=round(puissance, 1) if puissance is not None else None,
                simule=poste.id in ajoutes,
            )
        )
    return Carte3D(
        instant=instant,
        relief=relief(configuration),
        postes=postes,
        lignes=lignes,
        transits_de_reference=reference,
        scenario=scenario.nom if scenario is not None else None,
    )
