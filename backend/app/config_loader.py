"""Chargement et validation de la configuration (fichiers YAML du dossier ``config/``).

Exemple ::

    configuration = charger_configuration()                # dossier par défaut
    configuration = charger_configuration(Path("autre/"))  # tests, déploiement…

Toute la configuration est validée au chargement. En cas de problème,
:class:`ErreurConfiguration` liste toutes les erreurs trouvées, fichier par fichier,
pour que l'application refuse de démarrer avec un paramétrage incohérent.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from backend.app.chemins import DOSSIER_CONFIG_DEFAUT, RACINE_DEPOT
from backend.app.models.config import Configuration

#: Fichier YAML correspondant à chaque section de la configuration.
FICHIERS_CONFIGURATION: dict[str, str] = {
    "application": "application.yaml",
    "reseau": "reseau.yaml",
    "etats": "etats.yaml",
    "couches": "couches.yaml",
    "contraintes": "contraintes.yaml",
    "imports": "imports.yaml",
    "couts": "couts.yaml",
    "opendata": "opendata.yaml",
}

#: Fichiers facultatifs : absents, leur section prend les valeurs par défaut du modèle.
FICHIERS_FACULTATIFS = frozenset({"couts", "opendata"})

#: Variable d'environnement : dossier de configuration à utiliser.
VARIABLE_DOSSIER_CONFIG = "HTB_CONFIG_DIR"
#: Variable d'environnement : chemin du fichier SQLite (prioritaire sur application.yaml).
VARIABLE_CHEMIN_BASE = "HTB_CHEMIN_BASE"


class ErreurConfiguration(Exception):
    """La configuration est absente, illisible ou incohérente."""


def dossier_configuration() -> Path:
    """Dossier de configuration : ``HTB_CONFIG_DIR`` s'il est défini, sinon ``config/``."""
    valeur = os.environ.get(VARIABLE_DOSSIER_CONFIG)
    return Path(valeur) if valeur else DOSSIER_CONFIG_DEFAUT


def charger_configuration(
    dossier: Path | None = None, *, racine: Path = RACINE_DEPOT
) -> Configuration:
    """Lit, complète et valide l'ensemble des fichiers de configuration.

    Args:
        dossier: dossier contenant les fichiers YAML (par défaut : :func:`dossier_configuration`).
        racine: dossier de référence pour résoudre les chemins relatifs de la configuration.

    Raises:
        ErreurConfiguration: fichier manquant, YAML invalide ou contenu incohérent.
    """
    dossier = Path(dossier) if dossier is not None else dossier_configuration()
    brut = {
        section: lire_yaml(dossier / nom)
        for section, nom in FICHIERS_CONFIGURATION.items()
        if section not in FICHIERS_FACULTATIFS or (dossier / nom).is_file()
    }
    appliquer_variables_environnement(brut)
    try:
        return Configuration.model_validate(brut, context={"racine": racine})
    except ValidationError as erreur:
        raise ErreurConfiguration(formater_erreurs(erreur, dossier)) from erreur


def lire_yaml(chemin: Path) -> dict[str, Any]:
    """Lit un fichier YAML qui doit contenir un dictionnaire (lecture sûre : ``safe_load``)."""
    if not chemin.is_file():
        raise ErreurConfiguration(f"Fichier de configuration introuvable : {chemin}")
    try:
        with chemin.open(encoding="utf-8") as fichier:
            contenu = yaml.safe_load(fichier)
    except yaml.YAMLError as erreur:
        raise ErreurConfiguration(f"YAML invalide dans {chemin.name} :\n{erreur}") from erreur
    if not isinstance(contenu, dict):
        raise ErreurConfiguration(f"{chemin.name} doit contenir un dictionnaire YAML.")
    return contenu


def appliquer_variables_environnement(brut: dict[str, Any]) -> None:
    """Surcharge les valeurs qui dépendent du déploiement (voir docs/configuration.md)."""
    chemin_base = os.environ.get(VARIABLE_CHEMIN_BASE)
    if chemin_base:
        brut["application"].setdefault("base_de_donnees", {})["chemin"] = chemin_base


def formater_erreurs(erreur: ValidationError, dossier: Path) -> str:
    """Transforme les erreurs Pydantic en message lisible, une ligne par problème."""
    lignes = [f"Configuration invalide (dossier {dossier}) :"]
    for detail in erreur.errors():
        emplacement = detail["loc"]
        section = str(emplacement[0]) if emplacement else ""
        fichier = FICHIERS_CONFIGURATION.get(section, "références entre fichiers")
        chemin = ".".join(str(element) for element in emplacement[1:])
        message = str(detail["msg"]).removeprefix("Value error, ")
        prefixe = f"{fichier} › {chemin}" if chemin else fichier
        lignes += [f"  - {prefixe} : {ligne}" for ligne in message.splitlines()]
    return "\n".join(lignes)
