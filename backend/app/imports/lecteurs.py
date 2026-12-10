"""Lecteurs de fichiers : un adaptateur par type de fichier.

Un lecteur transforme le contenu brut d'un fichier en « lignes brutes » dont les
clés sont les champs de l'application (``ligne_id``, ``debut``…), grâce à la
correspondance de colonnes décrite dans ``config/imports.yaml``.

Ajouter un type de fichier (Excel, JSON…) : écrire une fonction de même signature
que :func:`lire_csv` et l'enregistrer dans :data:`LECTEURS`.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from backend.app.models.config import FormatFichier


class ErreurImport(Exception):
    """Fichier refusé (format inattendu ou données invalides) : rien n'a été importé."""

    def __init__(self, message: str, details: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.message = message
        self.details = list(details)


@dataclass(frozen=True)
class LigneBrute:
    """Ligne lue dans un fichier, avant contrôle des valeurs."""

    numero: int
    """Numéro de la ligne dans le fichier (l'en-tête est la ligne 1)."""
    valeurs: dict[str, str]
    """Valeur (texte, espaces retirés) de chaque champ de l'application."""


Lecteur = Callable[[bytes, FormatFichier], list[LigneBrute]]


def lire_csv(contenu: bytes, format_fichier: FormatFichier) -> list[LigneBrute]:
    """Lit un fichier CSV avec en-tête, selon le format décrit dans imports.yaml."""
    try:
        texte = contenu.decode(format_fichier.encodage)
    except UnicodeDecodeError as erreur:
        raise ErreurImport(f"Le fichier n'est pas encodé en {format_fichier.encodage}.") from erreur

    lecteur = csv.reader(io.StringIO(texte, newline=""), delimiter=format_fichier.separateur)
    en_tete = [colonne.strip() for colonne in next(lecteur, [])]
    if not any(en_tete):
        raise ErreurImport("Le fichier est vide.")

    if manquantes := sorted(set(format_fichier.colonnes.values()) - set(en_tete)):
        raise ErreurImport(
            f"Colonnes absentes : {', '.join(manquantes)}.",
            [
                f"Colonnes trouvées : {', '.join(en_tete)}.",
                f"Séparateur attendu : « {format_fichier.separateur} ».",
            ],
        )

    rang_colonne = {colonne: rang for rang, colonne in enumerate(en_tete)}
    lignes: list[LigneBrute] = []
    for cellules in lecteur:
        if not any(cellule.strip() for cellule in cellules):
            continue  # ligne vide
        valeurs = {
            champ: _cellule(cellules, rang_colonne[colonne])
            for champ, colonne in format_fichier.colonnes.items()
        }
        lignes.append(LigneBrute(numero=lecteur.line_num, valeurs=valeurs))
    return lignes


def _cellule(cellules: list[str], rang: int) -> str:
    return cellules[rang].strip() if rang < len(cellules) else ""


#: Lecteur à utiliser pour chaque valeur de ``type`` dans imports.yaml.
LECTEURS: dict[str, Lecteur] = {"csv": lire_csv}


def lire_fichier(contenu: bytes, format_fichier: FormatFichier) -> list[LigneBrute]:
    """Lit un fichier avec le lecteur correspondant à son type."""
    lecteur = LECTEURS.get(format_fichier.type)
    if lecteur is None:
        raise ErreurImport(f"Aucun lecteur pour les fichiers de type {format_fichier.type!r}.")
    return lecteur(contenu, format_fichier)
