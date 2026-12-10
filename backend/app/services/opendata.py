"""Données ouvertes d'EDF Corse : système électrique de l'île à un instant, couches de la carte.

Sources (``config/opendata.yaml``) :

* **production par filière au pas horaire** (fichier téléchargé, 2019 → dernière année
  publiée) : mesure à l'heure demandée, ou à défaut **profil de référence** = même jour et
  même heure de la dernière année disponible ;
* **production en temps réel** et **signal eCorsicaWatt** (lus en direct sur le portail,
  avec cache) : utilisés quand l'instant demandé est couvert ;
* **production annuelle** et **émissions de CO2** : bilan de l'année ;
* **registre des installations** : puissance installée par commune (couche « production ») ;
* **lignes HTA** aériennes et souterraines : couche « réseau HTA », projetée sur le schéma.

Hors connexion, seules les données en direct manquent : le reste vient des fichiers.
"""

from __future__ import annotations

import csv
import json
import logging
import time
import urllib.parse
import urllib.request
from collections.abc import Mapping
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from backend.app.models.config import ConfigOpenData, ConfigReseau, ProjectionCarte
from backend.app.models.domaine import (
    BilanAnnuelProduction,
    ParFiliere,
    ProductionCommune,
    ProductionElectrique,
    SignalEcorsicawatt,
    SystemeElectrique,
    TraceHta,
)

journal = logging.getLogger(__name__)

#: Colonnes du fichier horaire → filière de opendata.yaml (plusieurs colonnes s'additionnent).
COLONNES_HORAIRES = {
    "thermique_mw": "thermique",
    "importations_mw": "importations",
    "hydraulique_mw": "hydraulique",
    "micro_hydraulique_mw": "hydraulique",
    "photovoltaique_mw": "photovoltaique",
    "eolien_mw": "eolien",
    "bioenergies_mw": "bioenergies",
}
#: Colonnes du jeu « temps réel » → filière.
COLONNES_TEMPS_REEL = {
    "moteur_diesel": "thermique",
    "tac": "thermique",
    "liaisons": "importations",
    "hydraulique": "hydraulique",
    "micro_hydro": "hydraulique",
    "photovoltaique": "photovoltaique",
    "eolien": "eolien",
    "bioenergies": "bioenergies",
    "solde_stockage": "stockage",
}
#: Écart maximal entre l'instant demandé et la mesure « temps réel » retenue.
ECART_TEMPS_REEL = timedelta(minutes=30)
ECART_SIGNAL = timedelta(hours=1)


def _nombre(valeur: Any) -> float | None:
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return None


# --- Production horaire (fichier) ------------------------------------------------------------


@lru_cache(maxsize=2)
def _production_horaire(chemin: Path, fuseau: str) -> dict[datetime, dict[str, float | None]]:
    """Mesures horaires indexées par heure locale (sans fuseau), comme le reste de l'appli."""
    zone = ZoneInfo(fuseau)
    mesures: dict[datetime, dict[str, float | None]] = {}
    with chemin.open(encoding="utf-8") as fichier:
        for ligne in csv.DictReader(fichier):
            locale = datetime.fromisoformat(ligne.pop("date_heure")).astimezone(zone)
            mesures[locale.replace(tzinfo=None)] = {c: _nombre(v) for c, v in ligne.items()}
    return mesures


def _instant_de_reference(instant: datetime, mesures: Mapping[datetime, object]) -> datetime | None:
    """Même jour et même heure dans la dernière année qui a cette mesure (une année partielle,
    ou sans 29 février, est sautée)."""
    for annee in sorted({d.year for d in mesures}, reverse=True):
        try:
            candidat = instant.replace(year=annee, minute=0, second=0, microsecond=0)
        except ValueError:
            continue
        if candidat in mesures:
            return candidat
    return None


def production_a(
    instant: datetime, config: ConfigOpenData, fuseau: str
) -> ProductionElectrique | None:
    """Production de l'île à l'instant : temps réel, mesure horaire, ou profil de référence."""
    if (direct := _production_temps_reel(instant, config, fuseau)) is not None:
        return direct
    chemin = config.fichiers.production_horaire
    if chemin is None or not chemin.is_file():
        return None
    mesures = _production_horaire(chemin, fuseau)
    heure = instant.replace(minute=0, second=0, microsecond=0)
    if heure in mesures:
        return _production(mesures[heure], heure, "mesure_horaire", config)
    reference = _instant_de_reference(heure, mesures)
    if reference is None:
        return None
    return _production(mesures[reference], reference, "reference", config)


def _production(
    mesure: Mapping[str, float | None], date: datetime, source: str, config: ConfigOpenData
) -> ProductionElectrique:
    par_filiere: dict[str, float] = {}
    for colonne, filiere in COLONNES_HORAIRES.items():
        if (valeur := mesure.get(colonne)) is not None:
            par_filiere[filiere] = par_filiere.get(filiere, 0.0) + max(valeur, 0.0)
    return _assembler(
        par_filiere, date, source, config, mesure.get("cout_moyen_de_production_eur_mwh")
    )


def _assembler(
    par_filiere: Mapping[str, float],
    date: datetime,
    source: str,
    config: ConfigOpenData,
    cout: float | None = None,
) -> ProductionElectrique:
    total = sum(par_filiere.values())
    filieres = [
        ParFiliere(
            filiere=nom,
            libelle=definition.libelle,
            couleur=definition.couleur,
            couleur_sombre=definition.couleur_sombre,
            mw=round(par_filiere.get(nom, 0.0), 1),
            part=round(100 * par_filiere.get(nom, 0.0) / total, 1) if total else 0.0,
        )
        for nom, definition in config.filieres.items()
        if par_filiere.get(nom, 0.0) > 0.05
    ]
    enr = sum(par_filiere.get(n, 0.0) for n, d in config.filieres.items() if d.enr)
    return ProductionElectrique(
        source=source,
        date_mesure=date,
        total_mw=round(total, 1),
        filieres=filieres,
        part_enr=round(100 * enr / total, 1) if total else None,
        cout_eur_mwh=round(cout, 1) if cout is not None else None,
    )


# --- Données en direct (portail Data Fair) -------------------------------------------------------

_CACHE: dict[str, tuple[float, Any]] = {}


def _lire_en_direct(url: str, config: ConfigOpenData) -> Any:
    """Réponse JSON de l'API (mise en cache ``cache_s`` secondes), ou None en cas d'échec."""
    maintenant = time.monotonic()
    if (connu := _CACHE.get(url)) is not None and maintenant - connu[0] < config.temps_reel.cache_s:
        return connu[1]
    try:
        demande = urllib.request.Request(url, headers={"User-Agent": "htb-corse-prototype"})
        with urllib.request.urlopen(demande, timeout=config.temps_reel.delai_s) as reponse:
            corps = json.load(reponse)
    except (OSError, ValueError) as erreur:
        journal.warning("Open data EDF indisponible (%s) : %s", url, erreur)
        return None
    _CACHE[url] = (maintenant, corps)
    return corps


def _derniere_ligne_avant(
    url: str | None, champ: str, instant: datetime, config: ConfigOpenData, fuseau: str
) -> dict[str, Any] | None:
    """Ligne la plus récente du jeu dont ``champ`` (date) ne dépasse pas l'instant."""
    if not config.temps_reel.actif or not url:
        return None
    borne = instant.replace(tzinfo=ZoneInfo(fuseau)).isoformat()
    requete = {"size": "1", "sort": f"-{champ}", f"{champ}_lte": borne}
    corps = _lire_en_direct(f"{url}?{urllib.parse.urlencode(requete)}", config)
    resultats = (corps or {}).get("results") or []
    return resultats[0] if resultats else None


def _date_locale(texte: str, fuseau: str) -> datetime:
    return datetime.fromisoformat(texte).astimezone(ZoneInfo(fuseau)).replace(tzinfo=None)


def _production_temps_reel(
    instant: datetime, config: ConfigOpenData, fuseau: str
) -> ProductionElectrique | None:
    ligne = _derniere_ligne_avant(config.temps_reel.url_production, "date", instant, config, fuseau)
    if not ligne or not ligne.get("date"):
        return None
    date = _date_locale(ligne["date"], fuseau)
    if instant - date > ECART_TEMPS_REEL:
        return None
    par_filiere: dict[str, float] = {}
    for colonne, filiere in COLONNES_TEMPS_REEL.items():
        if (valeur := _nombre(ligne.get(colonne))) is not None:
            par_filiere[filiere] = par_filiere.get(filiere, 0.0) + max(valeur, 0.0)
    return _assembler(par_filiere, date, "temps_reel", config)


def signal_ecorsicawatt(
    instant: datetime, config: ConfigOpenData, fuseau: str
) -> SignalEcorsicawatt | None:
    """Signal eCorsicaWatt (tension du système électrique) de l'heure de l'instant."""
    ligne = _derniere_ligne_avant(
        config.temps_reel.url_ecorsicawatt, "dateheure", instant, config, fuseau
    )
    if not ligne or not ligne.get("dateheure"):
        return None
    date = _date_locale(ligne["dateheure"], fuseau)
    if instant - date > ECART_SIGNAL:
        return None
    return SignalEcorsicawatt(
        date=date,
        texte=str(ligne.get("signal_horaire_texte") or ""),
        couleur=str(ligne.get("signal_horaire_couleur") or ""),
        etat_recharge=ligne.get("etat_du_systeme_electrique_pour_la_recharge"),
        taux_recharge_conseille=_nombre(ligne.get("signal_horaire_taux_recharge_conseille")),
    )


# --- Bilan annuel --------------------------------------------------------------------------------


@lru_cache(maxsize=2)
def _annees(chemin: Path) -> dict[int, dict[str, Any]]:
    contenu = json.loads(chemin.read_text(encoding="utf-8"))
    return {int(a): v for a, v in contenu.get("annees", {}).items()}


def bilan_annuel(annee: int, config: ConfigOpenData) -> BilanAnnuelProduction | None:
    """Bilan de l'année demandée, ou de la dernière année publiée avant elle."""
    chemin = config.fichiers.production_annuelle
    if chemin is None or not chemin.is_file():
        return None
    annees = _annees(chemin)
    candidates = [a for a in annees if a <= annee and annees[a].get("total_mwh")]
    if not candidates:
        return None
    retenue = max(candidates)
    valeurs = annees[retenue]
    return BilanAnnuelProduction(
        annee=retenue,
        total_gwh=round(valeurs["total_mwh"] / 1000),
        part_enr=round(valeurs["part_enr"], 1) if valeurs.get("part_enr") else None,
        co2_kt=valeurs.get("co2_kt"),
    )


def systeme_electrique(instant: datetime, config: ConfigOpenData, fuseau: str) -> SystemeElectrique:
    """Production, signal eCorsicaWatt et bilan annuel de l'île à l'instant."""
    return SystemeElectrique(
        instant=instant,
        production=production_a(instant, config, fuseau),
        ecorsicawatt=signal_ecorsicawatt(instant, config, fuseau),
        annuel=bilan_annuel(instant.year, config),
    )


# --- Couches de la carte -------------------------------------------------------------------------


@lru_cache(maxsize=2)
def _json(chemin: Path) -> dict[str, Any]:
    return json.loads(chemin.read_text(encoding="utf-8"))


def production_installee(reseau: ConfigReseau, config: ConfigOpenData) -> list[ProductionCommune]:
    """Puissance installée par commune (registre), placée sur l'emplacement de la commune."""
    chemin = config.fichiers.production_installee
    if chemin is None or not chemin.is_file():
        return []
    vers_filiere = {nom: f for f, d in config.filieres.items() for nom in d.registre}
    communes = _json(chemin).get("communes", {})
    resultat: list[ProductionCommune] = []
    for emplacement in reseau.emplacements:
        donnees = communes.get(emplacement.id.removeprefix("C"))
        if not donnees:
            continue
        par_filiere: dict[str, float] = {}
        for nom, mw in donnees["filieres_mw"].items():
            filiere = vers_filiere.get(nom, "stockage")
            par_filiere[filiere] = par_filiere.get(filiere, 0.0) + mw
        total = sum(par_filiere.values())
        if total <= 0:
            continue
        resultat.append(
            ProductionCommune(
                commune=emplacement.nom,
                x=emplacement.x,
                y=emplacement.y,
                installations=donnees["installations"],
                total_mw=round(total, 2),
                filieres=[
                    ParFiliere(
                        filiere=f,
                        libelle=config.filieres[f].libelle,
                        couleur=config.filieres[f].couleur,
                        couleur_sombre=config.filieres[f].couleur_sombre,
                        mw=round(mw, 2),
                        part=round(100 * mw / total, 1),
                    )
                    for f, mw in sorted(par_filiere.items(), key=lambda e: -e[1])
                    if f in config.filieres
                ],
            )
        )
    return resultat


@lru_cache(maxsize=2)
def _traces_hta(chemin: Path, projection_json: str) -> tuple[TraceHta, ...]:
    """Tracés projetés (cache par fichier et par projection, celle-ci passée en JSON)."""
    projection = ProjectionCarte.model_validate_json(projection_json)
    traces = []
    for element in _json(chemin).get("features", []):
        points = [projection.projeter(x, y) for x, y in element["geometry"]["coordinates"]]
        traces.append(TraceHta(nature=element["properties"]["nature"], points=points))
    return tuple(traces)


def reseau_hta(reseau: ConfigReseau, config: ConfigOpenData) -> list[TraceHta]:
    """Lignes HTA projetées sur le schéma (vide sans projection GPS, ex. réseau de démo)."""
    chemin = config.fichiers.reseau_hta
    if reseau.projection is None or chemin is None or not chemin.is_file():
        return []
    return list(_traces_hta(chemin, reseau.projection.model_dump_json()))
