"""Fabrique de classeurs .xlsx minimaux pour les tests (sans dépendance externe)."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

_ESPACE = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_RELATIONS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_ORIGINE_EXCEL = datetime(1899, 12, 30)


def lettres_colonne(rang: int) -> str:
    """0 → « A », 26 → « AA »."""
    lettres = ""
    rang += 1
    while rang:
        rang, reste = divmod(rang - 1, 26)
        lettres = chr(ord("A") + reste) + lettres
    return lettres


def serie_excel(instant: datetime) -> float:
    """Date → numéro de série Excel."""
    return (instant - _ORIGINE_EXCEL) / timedelta(days=1)


def _cellule(reference: str, valeur: object) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, datetime):
        valeur = serie_excel(valeur)
    if isinstance(valeur, int | float) and not isinstance(valeur, bool):
        return f'<c r="{reference}"><v>{valeur!r}</v></c>'
    return f'<c r="{reference}" t="inlineStr"><is><t>{escape(str(valeur))}</t></is></c>'


def _feuille(lignes: Sequence[Sequence[object]]) -> str:
    contenu = "".join(
        f'<row r="{numero}">'
        + "".join(
            _cellule(f"{lettres_colonne(rang)}{numero}", valeur)
            for rang, valeur in enumerate(ligne)
        )
        + "</row>"
        for numero, ligne in enumerate(lignes, start=1)
    )
    return f'<worksheet xmlns="{_ESPACE}"><sheetData>{contenu}</sheetData></worksheet>'


def creer_classeur(feuilles: Mapping[str, Sequence[Sequence[object]]]) -> bytes:
    """Classeur dont chaque feuille est une liste de lignes (textes, nombres, dates, None)."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        declarations = "".join(
            f'<sheet name="{escape(nom)}" sheetId="{rang}" r:id="rId{rang}"/>'
            for rang, nom in enumerate(feuilles, start=1)
        )
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{_ESPACE}" xmlns:r="{_RELATIONS}">'
            f"<sheets>{declarations}</sheets></workbook>",
        )
        relations = "".join(
            f'<Relationship Id="rId{rang}" Target="worksheets/sheet{rang}.xml" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"/>'
            for rang in range(1, len(feuilles) + 1)
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{relations}</Relationships>",
        )
        for rang, lignes in enumerate(feuilles.values(), start=1):
            archive.writestr(f"xl/worksheets/sheet{rang}.xml", _feuille(lignes))
    return tampon.getvalue()
