"""Importe le classeur de référence fourni par EDF dans le dossier prive/.

Le classeur contient des éléments réels (coordonnées GPS des postes, un nom de
poste en clair) : tout ce qui en est tiré est écrit dans prive/,
jamais dans config/ ni dans data/.

Étapes :
1. lecture et contrôle du classeur (les incohérences sont affichées) ;
2. génération d'une configuration complète dans <sortie>/config/ : reseau.yaml
   construit à partir du classeur, autres fichiers repris de config/ (les règles
   métier de contraintes.yaml, propres au réseau fictif, sont retirées) ;
3. création de la base <sortie>/htb.sqlite et import de toutes les données.

Les postes sources (production, interconnexion) ne sont pas marqués dans le classeur :
ce sont les postes absents de la matrice des consommations (règle confirmée par EDF,
option --sources auto, par défaut). --sources permet aussi de les lister à la main.

Usage (depuis la racine du dépôt) :
    python scripts/importer_reference_edf.py reseau_et_contraintes_reference.xlsx
    python scripts/importer_reference_edf.py classeur.xlsx --sources Poste21,Poste45
    python scripts/importer_reference_edf.py classeur.xlsx --renommer NOM_REEL=Poste99

Renommages permanents : le fichier prive/sources/renommages.txt (une ligne ANCIEN=NOUVEAU,
« # » pour un commentaire) est lu à chaque import s'il existe, y compris au démarrage de
Docker. Il n'est pas versionné : il peut citer un nom réel à anonymiser.

Liaisons de secours : le fichier prive/sources/liaisons_secours.txt (une ligne
« Poste10=Poste24 » ou « Poste10=Poste24,Poste43 ») indique les postes qui réalimentent
un poste par le réseau HTA. Sans lui, l'origine est déduite quand le poste n'a qu'un
voisin HTB, et reste « à confirmer » sinon (GET /api/secours).

Puis, pour visualiser ce réseau :
    bash       : HTB_CONFIG_DIR=prive/reference_edf/config uvicorn backend.app.main:app
    PowerShell : $env:HTB_CONFIG_DIR="prive/reference_edf/config"; uvicorn backend.app.main:app
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du dépôt

import argparse
import json
import shutil
from datetime import datetime
from typing import Any

import yaml

from backend.app.chemins import RACINE_DEPOT
from backend.app.config_loader import (
    ErreurConfiguration,
    charger_configuration,
    dossier_configuration,
    lire_yaml,
)
from backend.app.db import depot
from backend.app.db.connexion import connexion_base, initialiser_base
from backend.app.imports import ErreurImport
from backend.app.imports.reference_edf import (
    DonneesReference,
    construire_reseau,
    deviner_sources,
    lire_reference,
)
from backend.app.models.config import CouvertureReference
from scripts._commun import afficher_erreur_import, configurer_console

DOSSIER_SORTIE_DEFAUT = RACINE_DEPOT / "prive" / "reference_edf"
#: Renommages appliqués à chaque import (fichier local, ignoré par git).
FICHIER_RENOMMAGES_DEFAUT = RACINE_DEPOT / "prive" / "sources" / "renommages.txt"
#: Origines des liaisons de secours confirmées par EDF (fichier local, ignoré par git).
FICHIER_SECOURS_DEFAUT = RACINE_DEPOT / "prive" / "sources" / "liaisons_secours.txt"
NOM_RESEAU = "Classeur de référence EDF"
ENTETE_FICHIER_GENERE = (
    "# Fichier généré par scripts/importer_reference_edf.py à partir du classeur EDF.\n"
    "# Données issues du classeur de référence EDF.\n\n"
)
MAX_AVERTISSEMENTS_AFFICHES = 25


def ecrire_yaml(chemin: Path, contenu: dict[str, Any]) -> None:
    """Écrit un fichier YAML lisible (ordre des clés conservé, accents non échappés)."""
    texte = yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False, width=100)
    chemin.write_text(ENTETE_FICHIER_GENERE + texte, encoding="utf-8")


def chemin_pour_configuration(chemin: Path) -> str:
    """Chemin relatif à la racine du dépôt s'il s'y trouve (configuration portable)."""
    try:
        return chemin.resolve().relative_to(RACINE_DEPOT).as_posix()
    except ValueError:
        return str(chemin.resolve())


def ecrire_configuration(
    source: Path,
    destination: Path,
    reseau: dict[str, Any],
    chemin_base: Path,
    couverture: CouvertureReference,
    etat_indisponible: str,
) -> None:
    """Configuration complète du réseau de référence, à partir de celle du dépôt."""
    destination.mkdir(parents=True, exist_ok=True)
    for fichier in ("couches.yaml", "imports.yaml", "couts.yaml", "opendata.yaml"):
        shutil.copyfile(source / fichier, destination / fichier)

    etats = lire_yaml(source / "etats.yaml")
    etats["etats"][etats["etat_par_defaut"]].update(
        libelle="Disponible", description="Ligne déclarée disponible dans le classeur de référence."
    )
    etats["etats"][etat_indisponible].update(
        libelle="Indisponible",
        description="Ligne déclarée indisponible dans le classeur de référence.",
    )
    ecrire_yaml(destination / "etats.yaml", etats)

    application = lire_yaml(source / "application.yaml")
    application["nom"] = "Réseau HTB Corse"
    application["base_de_donnees"] = {"chemin": chemin_pour_configuration(chemin_base)}
    application.setdefault("temps", {})["couverture_reference"] = {
        cle: [plage.model_dump(mode="json") for plage in plages]
        for cle, plages in couverture.items()
    }
    ecrire_yaml(destination / "application.yaml", application)

    contraintes = lire_yaml(source / "contraintes.yaml")
    contraintes["regles"] = []  # les règles du dépôt citent les lignes du réseau fictif
    ecrire_yaml(destination / "contraintes.yaml", contraintes)
    ecrire_yaml(destination / "reseau.yaml", reseau)


def enregistrer_donnees(chemin_base: Path, donnees: DonneesReference, fichier: str) -> int:
    """Enregistre toutes les données du classeur dans une transaction unique."""
    maintenant = datetime.now().replace(microsecond=0)
    with connexion_base(chemin_base) as connexion, connexion:
        nb = depot.enregistrer_periodes(connexion, donnees.historique, importe_le=maintenant)
        nb += depot.enregistrer_periodes(connexion, donnees.previsionnel, importe_le=maintenant)
        nb += depot.enregistrer_transits(connexion, donnees.transits)
        nb += depot.enregistrer_contraintes_texte(connexion, donnees.contraintes_texte)
        nb += depot.enregistrer_consommations(connexion, donnees.consommations)
        depot.journaliser_import(
            connexion,
            type_import="reference_edf",
            fichier=fichier,
            format_fichier="reference_edf",
            nb_enregistrements=nb,
            importe_le=maintenant,
        )
    return nb


def lire_renommages(valeurs: list[str]) -> dict[str, str]:
    """« ANCIEN=NOUVEAU » → dictionnaire de renommages."""
    renommages: dict[str, str] = {}
    for valeur in valeurs:
        ancien, signe, nouveau = valeur.partition("=")
        if not signe or not ancien or not nouveau:
            raise SystemExit(f"--renommer attend ANCIEN=NOUVEAU (reçu : {valeur!r})")
        renommages[ancien] = nouveau
    return renommages


def lire_liaisons_secours(chemin: Path) -> dict[str, list[str]]:
    """« Poste10=Poste24,Poste43 » → {"Poste10": ["Poste24", "Poste43"]} (absent : vide)."""
    liaisons: dict[str, list[str]] = {}
    for ligne in lire_fichier_renommages(chemin):
        poste, signe, secours = ligne.partition("=")
        noms = [nom.strip() for nom in secours.split(",") if nom.strip()]
        if not signe or not poste.strip() or not noms:
            raise SystemExit(f"{chemin.name} : ligne attendue POSTE=SECOURS[,SECOURS] ({ligne!r})")
        liaisons[poste.strip()] = noms
    return liaisons


def appliquer_liaisons_secours(reseau: dict[str, Any], liaisons: dict[str, list[str]]) -> list[str]:
    """Renseigne ``secours_depuis`` des postes cités ; renvoie les postes inconnus."""
    postes = {poste["id"]: poste for poste in reseau["postes"]}
    cites = set(liaisons) | {nom for noms in liaisons.values() for nom in noms}
    for poste, secours in liaisons.items():
        if poste in postes:
            postes[poste]["secours_depuis"] = secours
    return sorted(cites - postes.keys())


def lire_consommations_communes(chemin: Path | None) -> dict[str, dict[str, Any]]:
    """Consommations par code INSEE (open data EDF, scripts/telecharger_opendata_corse.py)."""
    if chemin is None or not chemin.is_file():
        return {}
    return json.loads(chemin.read_text(encoding="utf-8")).get("communes", {})


def lire_fichier_renommages(chemin: Path) -> list[str]:
    """Lignes « ANCIEN=NOUVEAU » d'un fichier de renommages (absent : aucune)."""
    if not chemin.is_file():
        return []
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    return [ligne.strip() for ligne in lignes if ligne.strip() and not ligne.startswith("#")]


def main(arguments: list[str] | None = None) -> int:
    """Point d'entrée du script."""
    configurer_console()
    analyseur = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    analyseur.add_argument("fichier", type=Path, help="classeur .xlsx de référence")
    analyseur.add_argument("--sortie", type=Path, default=DOSSIER_SORTIE_DEFAUT)
    analyseur.add_argument(
        "--sources",
        default="auto",
        help="postes sources séparés par des virgules, « auto » (défaut : postes sans "
        "consommation) ou « aucune »",
    )
    analyseur.add_argument(
        "--renommer",
        action="append",
        default=[],
        metavar="ANCIEN=NOUVEAU",
        help="renomme un poste partout où il apparaît (répétable)",
    )
    analyseur.add_argument(
        "--fichier-renommages",
        type=Path,
        default=FICHIER_RENOMMAGES_DEFAUT,
        help="fichier ANCIEN=NOUVEAU appliqué avant --renommer (défaut : %(default)s)",
    )
    analyseur.add_argument(
        "--fichier-secours",
        type=Path,
        default=FICHIER_SECOURS_DEFAUT,
        help="origines des liaisons de secours, POSTE=SECOURS[,…] (défaut : %(default)s)",
    )
    options = analyseur.parse_args(arguments)
    if not options.fichier.is_file():
        print(f"Fichier introuvable : {options.fichier}", file=sys.stderr)
        return 1

    source_configuration = dossier_configuration()
    try:
        modele = charger_configuration(source_configuration)
    except ErreurConfiguration as erreur:
        print(erreur, file=sys.stderr)
        return 2
    print(f"Lecture de {options.fichier.name}…")
    try:
        donnees = lire_reference(
            options.fichier.read_bytes(),
            modele.imports.reference_edf,
            lire_renommages(
                [*lire_fichier_renommages(options.fichier_renommages), *options.renommer]
            ),
        )
    except ErreurImport as erreur:
        afficher_erreur_import(options.fichier, erreur)
        return 1

    if options.sources == "auto":
        sources = deviner_sources(donnees)
        print(
            "Sources supposées (absentes de la matrice des consommations) : " + ", ".join(sources)
        )
    elif options.sources == "aucune":
        sources = []
    else:
        sources = [s.strip() for s in options.sources.split(",") if s.strip()]
        if inconnues := set(sources) - {p.nom for p in donnees.postes}:
            print(f"Postes sources inconnus : {', '.join(sorted(inconnues))}", file=sys.stderr)
            return 1

    chemin_base = options.sortie / "htb.sqlite"
    dossier_config = options.sortie / "config"
    try:
        reseau = construire_reseau(
            donnees,
            modele.imports.reference_edf,
            modele.reseau,
            nom=NOM_RESEAU,
            sources=sources,
            consommations_communes=lire_consommations_communes(
                modele.opendata.fichiers.consommation_communes
            ),
        )
    except ErreurImport as erreur:
        afficher_erreur_import(options.fichier, erreur)
        return 1
    liaisons = lire_liaisons_secours(options.fichier_secours)
    if inconnus := appliquer_liaisons_secours(reseau, liaisons):
        print(f"Liaisons de secours : postes inconnus {', '.join(inconnus)}", file=sys.stderr)
        return 1
    if liaisons:
        print(f"Liaisons de secours renseignées : {len(liaisons)} poste(s).")
    ecrire_configuration(
        source_configuration,
        dossier_config,
        reseau,
        chemin_base,
        donnees.couverture,
        modele.imports.reference_edf.etat_indisponible,
    )
    try:
        configuration = charger_configuration(dossier_config)
    except ErreurConfiguration as erreur:
        print(erreur, file=sys.stderr)
        return 2

    chemin_base.unlink(missing_ok=True)
    initialiser_base(chemin_base, configuration.reseau)
    nb = enregistrer_donnees(chemin_base, donnees, options.fichier.name)

    print(
        f"Import terminé : {len(donnees.postes)} postes, {len(donnees.lignes)} lignes, "
        f"{len(donnees.historique)} périodes historiques, {len(donnees.previsionnel)} prévues, "
        f"{len(donnees.transits)} transits, {len(donnees.contraintes_texte)} textes de "
        f"contraintes, {len(donnees.consommations)} consommations ({nb} enregistrements)."
    )
    print(f"Configuration : {dossier_config}\nBase : {chemin_base}")
    if donnees.avertissements:
        print(f"{len(donnees.avertissements)} point(s) à vérifier dans le classeur :")
        for avertissement in donnees.avertissements[:MAX_AVERTISSEMENTS_AFFICHES]:
            print(f"  ! {avertissement}")
        if len(donnees.avertissements) > MAX_AVERTISSEMENTS_AFFICHES:
            print(f"  … et {len(donnees.avertissements) - MAX_AVERTISSEMENTS_AFFICHES} autre(s).")
    print(
        f"Visualiser : HTB_CONFIG_DIR={chemin_pour_configuration(dossier_config)} "
        "uvicorn backend.app.main:app"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
