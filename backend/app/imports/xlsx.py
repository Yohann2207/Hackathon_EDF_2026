"""Lecture minimale des classeurs Excel (.xlsx), sans dépendance externe.

Un fichier .xlsx est une archive zip de fichiers XML. Ce module en lit les
feuilles sous forme de tableaux de valeurs brutes (textes, nombres), sans mise en
forme ni formules. C'est suffisant pour des tables de données ; pour des
classeurs plus riches, openpyxl reste la référence.

Les dates Excel sont des nombres (jours depuis le 30/12/1899) : voir :func:`date_excel`.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator
from datetime import datetime, timedelta
from xml.etree import ElementTree

from backend.app.imports.lecteurs import ErreurImport

_ESPACE = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_RELATION = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_ORIGINE_DATES_EXCEL = datetime(1899, 12, 30)
_REFERENCE_CELLULE = re.compile(r"([A-Z]+)(\d+)")

#: Valeur d'une cellule : texte, nombre, ou None si vide.
Valeur = str | float | None


def date_excel(valeur: float) -> datetime:
    """Convertit un numéro de série Excel en date, arrondie à la seconde."""
    instant = _ORIGINE_DATES_EXCEL + timedelta(days=valeur)
    return (instant + timedelta(milliseconds=500)).replace(microsecond=0)


def _rang_colonne(lettres: str) -> int:
    """« A » → 0, « Z » → 25, « AA » → 26…"""
    rang = 0
    for lettre in lettres:
        rang = rang * 26 + ord(lettre) - ord("A") + 1
    return rang - 1


class Classeur:
    """Classeur .xlsx ouvert en mémoire, lu feuille par feuille."""

    def __init__(self, contenu: bytes) -> None:
        try:
            self._archive = zipfile.ZipFile(io.BytesIO(contenu))
            self._chaines = self._lire_chaines_partagees()
            self._feuilles = self._lire_index_feuilles()
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as erreur:
            raise ErreurImport("Le fichier n'est pas un classeur Excel (.xlsx) valide.") from erreur

    @property
    def noms_feuilles(self) -> list[str]:
        """Noms des feuilles, dans l'ordre du classeur."""
        return list(self._feuilles)

    def lignes(self, feuille: str) -> Iterator[list[Valeur]]:
        """Lignes d'une feuille ; chaque ligne est complétée par None là où une cellule est vide."""
        chemin = self._feuilles.get(feuille)
        if chemin is None:
            raise ErreurImport(
                f"Feuille « {feuille} » absente du classeur "
                f"(feuilles trouvées : {', '.join(self._feuilles)})."
            )
        with self._archive.open(chemin) as flux:
            for _, element in ElementTree.iterparse(flux):
                if element.tag == f"{_ESPACE}row":
                    yield self._valeurs_ligne(element)
                    element.clear()

    def table(self, feuille: str) -> list[list[Valeur]]:
        """Toutes les lignes d'une feuille."""
        return list(self.lignes(feuille))

    def _valeurs_ligne(self, ligne: ElementTree.Element) -> list[Valeur]:
        valeurs: list[Valeur] = []
        for cellule in ligne.iter(f"{_ESPACE}c"):
            correspondance = _REFERENCE_CELLULE.fullmatch(cellule.get("r", ""))
            rang = _rang_colonne(correspondance.group(1)) if correspondance else len(valeurs)
            valeurs.extend([None] * (rang - len(valeurs)))
            valeurs.append(self._valeur_cellule(cellule))
        return valeurs

    def _valeur_cellule(self, cellule: ElementTree.Element) -> Valeur:
        type_cellule = cellule.get("t")
        brute = cellule.find(f"{_ESPACE}v")
        if type_cellule == "inlineStr":
            return "".join(t.text or "" for t in cellule.iter(f"{_ESPACE}t"))
        if brute is None or brute.text is None:
            return None
        if type_cellule == "s":
            return self._chaines[int(brute.text)]
        if type_cellule in ("str", "b"):
            return brute.text
        if type_cellule == "e":  # cellule en erreur (#N/A…)
            return None
        return float(brute.text)

    def _lire_chaines_partagees(self) -> list[str]:
        if "xl/sharedStrings.xml" not in self._archive.namelist():
            return []
        racine = ElementTree.fromstring(self._archive.read("xl/sharedStrings.xml"))
        return [
            "".join(t.text or "" for t in element.iter(f"{_ESPACE}t"))
            for element in racine.findall(f"{_ESPACE}si")
        ]

    def _lire_index_feuilles(self) -> dict[str, str]:
        classeur = ElementTree.fromstring(self._archive.read("xl/workbook.xml"))
        relations = ElementTree.fromstring(self._archive.read("xl/_rels/workbook.xml.rels"))
        cibles = {relation.get("Id"): relation.get("Target", "") for relation in relations}
        index: dict[str, str] = {}
        for feuille in classeur.iter(f"{_ESPACE}sheet"):
            cible = cibles[feuille.get(_RELATION)].lstrip("/")
            index[feuille.get("name", "")] = cible if cible.startswith("xl/") else f"xl/{cible}"
        return index
