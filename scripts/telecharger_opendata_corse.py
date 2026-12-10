"""Télécharge les données ouvertes d'EDF Corse utilisées par l'application.

Source : portail open data d'EDF (https://opendata.edf.fr, organisation SEI-Corse, anciennement
opendata-corse.edf.fr), sous Licence Ouverte. Chaque jeu est lu page par page avec l'API
Data Fair du portail, puis réduit au strict nécessaire dans ``data/opendata/`` :

=====================================  ======================================================
Fichier produit                        Contenu
=====================================  ======================================================
consommation_communes.json             consommation annuelle de chaque commune (dernière année)
production_horaire.csv                 production par filière et coût de production, au pas
                                       horaire (depuis 2019)
production_annuelle.json               production annuelle par filière, part EnR, émissions CO2
production_installee_communes.json     puissance installée par commune et par filière
                                       (registre des installations)
reseau_hta_corse.geojson               tracés simplifiés des lignes HTA, aériennes et
                                       souterraines (réseau de secours des postes)
=====================================  ======================================================

La production en temps réel et le signal eCorsicaWatt changent en continu : ils sont lus
directement par l'API (``backend/app/services/opendata.py``), pas téléchargés ici.

Usage (depuis la racine du dépôt) :
    python scripts/telecharger_opendata_corse.py            # tous les jeux
    python scripts/telecharger_opendata_corse.py hta conso  # seulement certains
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.chemins import RACINE_DEPOT
from scripts.telecharger_zones_protegees import simplifier

API = "https://opendata.edf.fr/data-fair/api/v1/datasets"
DOSSIER_SORTIE = RACINE_DEPOT / "data" / "opendata"
ATTRIBUTION = "EDF SEI-Corse · opendata.edf.fr · Licence Ouverte"
DELAI_S = 120
TAILLE_PAGE = 10000
#: Simplification des tracés HTA, en degrés (≈ 80 m) : couche de fond, pas de mesure.
TOLERANCE_HTA = 0.0008

JEUX = {
    "conso": "consommation-annuelle-par-commune-corse",
    "horaire": "production-d-electricite-par-filiere-et-couts-de-production-au-pas-horaire-corse",
    "annuel": "production-annuelle-delectricite-par-filiere-corse",
    "co2": "emissions-c02-corse",
    "registre": (
        "registre-national-des-installations-de-production-et-de-stockage-delectricite-corse"
    ),
    "hta_aerien": "lignes-haute-tension-hta-aerien-cor",
    "hta_souterrain": "lignes-haute-tension-hta-souterrain-cor",
}


def _obtenir(url: str) -> bytes:
    requete = urllib.request.Request(url, headers={"User-Agent": "htb-corse-prototype"})
    with urllib.request.urlopen(requete, timeout=DELAI_S) as reponse:
        return reponse.read()


def lignes(jeu: str, colonnes: list[str] | None = None) -> Iterator[dict[str, Any]]:
    """Toutes les lignes d'un jeu (pagination ``next`` de l'API Data Fair)."""
    parametres = {"size": str(TAILLE_PAGE)}
    if colonnes:
        parametres["select"] = ",".join(colonnes)
    url: str | None = f"{API}/{jeu}/lines?{urllib.parse.urlencode(parametres)}"
    while url:
        page = json.loads(_obtenir(url))
        yield from page.get("results", [])
        url = page.get("next") if page.get("results") else None


def _nombre(valeur: Any) -> float | None:
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return None


def _ecrire_json(nom: str, contenu: Any) -> None:
    chemin = DOSSIER_SORTIE / nom
    chemin.write_text(
        json.dumps(contenu, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"  {nom} : {chemin.stat().st_size // 1024} Ko")


# --- Jeux ------------------------------------------------------------------------------------


def consommation() -> None:
    """Consommation annuelle par commune, tous secteurs confondus, pour la dernière année."""
    par_commune: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    noms: dict[str, str] = {}
    for ligne in lignes(JEUX["conso"], ["code_insee", "commune", "annee", "consommation_mwh"]):
        code, annee = ligne.get("code_insee"), _nombre(ligne.get("annee"))
        mwh = _nombre(ligne.get("consommation_mwh"))
        if code and annee and mwh is not None:
            par_commune[code][int(annee)] += mwh
            noms[code] = str(ligne.get("commune", "")).title()
    communes = {}
    for code, annees in sorted(par_commune.items()):
        derniere = max(annees)
        communes[code] = {"nom": noms[code], "annee": derniere, "mwh": round(annees[derniere])}
    _ecrire_json(
        "consommation_communes.json",
        {"attribution": ATTRIBUTION, "jeu": JEUX["conso"], "communes": communes},
    )


COLONNES_HORAIRES = [
    "date_heure",
    "production_totale_mw",
    "thermique_mw",
    "hydraulique_mw",
    "micro_hydraulique_mw",
    "photovoltaique_mw",
    "eolien_mw",
    "bioenergies_mw",
    "importations_mw",
    "cout_moyen_de_production_eur_mwh",
]


def production_horaire() -> None:
    """Production horaire par filière (MW) et coût moyen de production (€/MWh)."""
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, lineterminator="\n")
    ecrivain.writerow(COLONNES_HORAIRES)
    rangs = sorted(lignes(JEUX["horaire"], COLONNES_HORAIRES), key=lambda r: r["date_heure"])
    for ligne in rangs:
        valeurs = [_nombre(ligne.get(c)) for c in COLONNES_HORAIRES[1:]]
        ecrivain.writerow(
            [ligne["date_heure"], *("" if v is None else round(v, 2) for v in valeurs)]
        )
    chemin = DOSSIER_SORTIE / "production_horaire.csv"
    chemin.write_text(tampon.getvalue(), encoding="utf-8", newline="\n")
    print(f"  production_horaire.csv : {len(rangs)} heures, {chemin.stat().st_size // 1024} Ko")


def production_annuelle() -> None:
    """Production annuelle par filière (MWh), part EnR et émissions de CO2 (kt)."""
    filieres = [
        "bioenergie",
        "eolien",
        "hydraulique",
        "liaisons",
        "moteurs_diesel",
        "solaire_photovoltaique",
        "turbines_a_combustion_fioul",
    ]
    annees: dict[int, dict[str, Any]] = {}
    for ligne in lignes(JEUX["annuel"]):
        annee = int(_nombre(ligne.get("annee_prod")) or 0)
        annees[annee] = {
            "total_mwh": _nombre(ligne.get("total")),
            "part_enr": _nombre(ligne.get("part_enr")),
            "filieres_mwh": {f: _nombre(ligne.get(f)) for f in filieres},
        }
    for ligne in lignes(JEUX["co2"]):
        annee = int(_nombre(ligne.get("annee")) or 0)
        annees.setdefault(annee, {})["co2_kt"] = _nombre(ligne.get("emissions_realisees_kt"))
    _ecrire_json(
        "production_annuelle.json",
        {
            "attribution": ATTRIBUTION,
            "jeux": [JEUX["annuel"], JEUX["co2"]],
            "annees": {str(a): annees[a] for a in sorted(annees)},
        },
    )


def production_installee() -> None:
    """Puissance installée (MW) par commune d'implantation et par filière, en service."""
    par_commune: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    nombre: dict[str, int] = defaultdict(int)
    colonnes = ["codeinseecommuneimplantation", "filiere", "puismaxinstallee", "regime"]
    for ligne in lignes(JEUX["registre"], colonnes):
        code = ligne.get("codeinseecommuneimplantation")
        puissance_kw = _nombre(ligne.get("puismaxinstallee"))
        if not code or puissance_kw is None or ligne.get("regime") not in (None, "En service"):
            continue
        par_commune[code][str(ligne.get("filiere") or "Autre")] += puissance_kw / 1000
        nombre[code] += 1
    communes = {
        code: {
            "installations": nombre[code],
            "filieres_mw": {f: round(mw, 3) for f, mw in sorted(filieres.items())},
        }
        for code, filieres in sorted(par_commune.items())
    }
    _ecrire_json(
        "production_installee_communes.json",
        {"attribution": ATTRIBUTION, "jeu": JEUX["registre"], "communes": communes},
    )


def reseau_hta() -> None:
    """Tracés des lignes HTA en exploitation, simplifiés, avec leur nature (aérien/souterrain)."""
    elements = []
    for nature, jeu in (("aerien", JEUX["hta_aerien"]), ("souterrain", JEUX["hta_souterrain"])):
        for ligne in lignes(jeu, ["statut", "geo_shape"]):
            forme = ligne.get("geo_shape")
            forme = json.loads(forme) if isinstance(forme, str) else forme
            if not forme or forme.get("type") not in ("LineString", "MultiLineString"):
                continue
            traces = (
                [forme["coordinates"]] if forme["type"] == "LineString" else forme["coordinates"]
            )
            for trace in traces:
                points = simplifier([(x, y) for x, y, *_ in trace], TOLERANCE_HTA)
                if len(points) >= 2:
                    elements.append(
                        {
                            "type": "Feature",
                            "properties": {"nature": nature},
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [[round(x, 5), round(y, 5)] for x, y in points],
                            },
                        }
                    )
    _ecrire_json(
        "reseau_hta_corse.geojson",
        {
            "type": "FeatureCollection",
            "properties": {
                "attribution": ATTRIBUTION,
                "jeux": [JEUX["hta_aerien"], JEUX["hta_souterrain"]],
            },
            "features": elements,
        },
    )


ACTIONS: dict[str, Callable[[], None]] = {
    "conso": consommation,
    "horaire": production_horaire,
    "annuel": production_annuelle,
    "registre": production_installee,
    "hta": reseau_hta,
}


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyseur.add_argument("jeux", nargs="*", choices=list(ACTIONS), help="jeux à télécharger")
    options = analyseur.parse_args()
    DOSSIER_SORTIE.mkdir(parents=True, exist_ok=True)
    for nom in options.jeux or ACTIONS:
        print(f"{nom}…")
        ACTIONS[nom]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
