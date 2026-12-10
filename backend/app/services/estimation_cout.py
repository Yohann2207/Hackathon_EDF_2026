"""Estimation indicative du coût d'une nouvelle liaison (paramètres de ``config/couts.yaml``).

Pour une ligne entre deux postes géolocalisés :

1. **longueur** = distance à vol d'oiseau × ``coefficient_detour`` ;
2. le tracé droit est découpé en tronçons d'environ ``pas_echantillonnage_km`` ; le milieu
   de chaque tronçon dit s'il est **en mer** (hors du contour de l'île : câble sous-marin) ou
   à terre, et dans quelles **zones protégées** il se trouve ;
3. à terre, coût du tronçon = coût au km du type de liaison et de la tension × multiplicateur
   de la zone la plus contraignante ; en mer, coût du câble sous-marin ;
4. le total à terre est multiplié par le coefficient du **relief** (dénivelé cumulé par km,
   API altimétrique IGN).

Sans coordonnées GPS (réseau de démonstration), la longueur est déduite du schéma grâce aux
lignes dont la longueur est connue, sans mer, zones ni relief : l'estimation le signale.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from backend.app.models.config import ConfigCouts, ConfigReseau, Poste
from backend.app.models.domaine import EstimationCout, LigneAjoutee, ReliefLigne, ZoneTraversee
from backend.app.services.geographie import (
    Geographie,
    Point,
    charger_geographie,
    distance_km,
    milieux_troncons,
)
from backend.app.services.relief import FournisseurRelief, fournisseur_ign

ALERTE_SANS_GPS = (
    "Postes sans coordonnées GPS : longueur estimée sur le schéma, sans mer, zones protégées "
    "ni relief."
)
ALERTE_RELIEF_INDISPONIBLE = "Relief non pris en compte (service altimétrique IGN injoignable)."
ALERTE_LONGUEUR_INCONNUE = "Longueur inconnue : coût non estimé."
#: Nombre maximal de tronçons analysés par ligne (garde-fou pour les très longues lignes).
TRONCONS_MAX = 2000


class ErreurEstimation(ValueError):
    """Ligne impossible à estimer (type de liaison inconnu)."""


@dataclass
class _Cumul:
    """Kilomètres et coût cumulés pour une catégorie de zone traversée."""

    km: float = 0.0
    noms: set[str] = field(default_factory=set)


def _position(poste: Poste) -> Point | None:
    if poste.latitude is None or poste.longitude is None:
        return None
    return (poste.longitude, poste.latitude)


def _distance_schema(a: Poste, b: Poste) -> float | None:
    """Distance entre deux postes sur le schéma (unités libres), si les deux sont placés."""
    if a.x is None or a.y is None or b.x is None or b.y is None:
        return None
    return math.hypot(a.x - b.x, a.y - b.y)


def km_par_unite_schema(reseau: ConfigReseau) -> float | None:
    """Échelle du schéma, déduite des lignes dont la longueur réelle est connue (médiane)."""
    rapports = []
    for ligne in reseau.lignes:
        distance = _distance_schema(
            reseau.postes_par_id[ligne.poste_a], reseau.postes_par_id[ligne.poste_b]
        )
        if ligne.longueur_km and distance:
            rapports.append(ligne.longueur_km / distance)
    return statistics.median(rapports) if rapports else None


def estimer_ligne(
    ligne: LigneAjoutee,
    tension_kv: int,
    reseau: ConfigReseau,
    couts: ConfigCouts,
    geographie: Geographie,
    relief: FournisseurRelief,
) -> EstimationCout:
    """Coût estimé d'une ligne ajoutée (le réseau doit contenir ses deux extrémités).

    Raises:
        ErreurEstimation: type de liaison absent de couts.yaml.
    """
    nom_type = ligne.type_liaison or couts.type_par_defaut
    type_liaison = couts.types_liaison.get(nom_type)
    if type_liaison is None:
        connus = ", ".join(couts.types_liaison)
        raise ErreurEstimation(f"Type de liaison inconnu : {nom_type!r} (connus : {connus}).")
    a, b = reseau.postes_par_id[ligne.poste_a], reseau.postes_par_id[ligne.poste_b]
    commun = {
        "ligne_id": ligne.id,
        "type_liaison": nom_type,
        "libelle_type": type_liaison.libelle,
        "tension_kv": tension_kv,
        "devise": couts.devise,
    }
    cout_km = type_liaison.cout_pour(tension_kv)

    depart, arrivee = _position(a), _position(b)
    if depart is None or arrivee is None:
        return _estimation_sur_schema(a, b, reseau, couts, cout_km, commun)

    directe = distance_km(depart, arrivee)
    longueur = directe * couts.coefficient_detour
    nombre = min(TRONCONS_MAX, max(1, round(longueur / couts.pas_echantillonnage_km)))
    km_troncon = longueur / nombre

    km_mer, cout_terre = 0.0, 0.0
    cumuls: dict[str, _Cumul] = {}
    for milieu in milieux_troncons(depart, arrivee, nombre):
        if geographie.en_mer(milieu):
            km_mer += km_troncon
            continue
        multiplicateur, categorie = 1.0, None
        for zone in geographie.zones_contenant(milieu):
            for nom_categorie, definition in couts.zones.items():
                if zone.nature in definition.natures:
                    cumul = cumuls.setdefault(nom_categorie, _Cumul())
                    cumul.noms.add(zone.nom)
                    facteur = definition.multiplicateur.get(nom_type, 1.0)
                    if facteur > multiplicateur:
                        multiplicateur, categorie = facteur, nom_categorie
        if categorie is not None:
            cumuls[categorie].km += km_troncon
        cout_terre += km_troncon * cout_km * multiplicateur

    alertes: list[str] = []
    profil = relief(depart, arrivee)
    relief_ligne = None
    if profil is None:
        if couts.relief.actif:
            alertes.append(ALERTE_RELIEF_INDISPONIBLE)
    else:
        m_par_km = profil.denivele_cumule_m / directe if directe > 0 else 0.0
        classe = couts.relief.classe(m_par_km)
        relief_ligne = ReliefLigne(
            denivele_cumule_m=round(profil.denivele_cumule_m),
            m_par_km=round(m_par_km, 1),
            altitude_max_m=round(profil.altitude_max_m),
            classe=classe.libelle,
            multiplicateur=classe.multiplicateur,
        )
        cout_terre *= classe.multiplicateur

    zones = _zones_traversees(cumuls, couts, nom_type)
    alertes += _alertes_zones(zones, couts)
    if km_mer > 0 and couts.mer.alerte:
        alertes.append(couts.mer.alerte.format(km=f"{km_mer:.1f}"))
    cout = cout_terre + km_mer * couts.mer.cout_pour(tension_kv)
    return EstimationCout(
        **commun,
        distance_directe_km=round(directe, 2),
        longueur_km=round(longueur, 2),
        km_mer=round(km_mer, 2),
        zones=zones,
        relief=relief_ligne,
        cout=round(cout, 3),
        geographie_connue=True,
        alertes=alertes,
    )


def _estimation_sur_schema(
    a: Poste,
    b: Poste,
    reseau: ConfigReseau,
    couts: ConfigCouts,
    cout_km: float,
    commun: dict[str, Any],
) -> EstimationCout:
    """Repli sans GPS : longueur mesurée sur le schéma, mise à l'échelle des lignes connues."""
    echelle = km_par_unite_schema(reseau)
    distance = _distance_schema(a, b)
    if echelle is None or distance is None:
        return EstimationCout(
            **commun,
            distance_directe_km=None,
            longueur_km=None,
            cout=None,
            geographie_connue=False,
            alertes=[ALERTE_LONGUEUR_INCONNUE],
        )
    directe = distance * echelle
    longueur = directe * couts.coefficient_detour
    return EstimationCout(
        **commun,
        distance_directe_km=round(directe, 2),
        longueur_km=round(longueur, 2),
        cout=round(longueur * cout_km, 3),
        geographie_connue=False,
        alertes=[ALERTE_SANS_GPS],
    )


def _zones_traversees(
    cumuls: dict[str, _Cumul], couts: ConfigCouts, nom_type: str
) -> list[ZoneTraversee]:
    return [
        ZoneTraversee(
            categorie=nom,
            libelle=couts.zones[nom].libelle,
            km=round(cumul.km, 2),
            multiplicateur=couts.zones[nom].multiplicateur.get(nom_type, 1.0),
            noms=sorted(cumul.noms),
        )
        for nom, cumul in cumuls.items()
        if cumul.km > 0
    ]


def _alertes_zones(zones: Sequence[ZoneTraversee], couts: ConfigCouts) -> list[str]:
    return [
        modele.format(zones=", ".join(zone.noms[:3]), km=f"{zone.km:.1f}")
        for zone in zones
        if (modele := couts.zones[zone.categorie].alerte)
    ]


def estimer_lignes(
    lignes: Sequence[LigneAjoutee],
    reseau: ConfigReseau,
    couts: ConfigCouts,
    relief: FournisseurRelief | None = None,
) -> list[EstimationCout]:
    """Estimation de chaque ligne ajoutée (``reseau`` : réseau étendu de la simulation)."""
    if not lignes:
        return []
    geographie = charger_geographie(couts.fichiers.contour, couts.fichiers.zones_protegees)
    relief = relief or fournisseur_ign(couts.relief)
    return [
        estimer_ligne(
            ligne, reseau.lignes_par_id[ligne.id].tension_kv, reseau, couts, geographie, relief
        )
        for ligne in lignes
    ]
