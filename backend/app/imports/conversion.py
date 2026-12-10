"""Contrôle et conversion des lignes brutes en objets métier.

Toutes les erreurs d'un fichier sont collectées (et pas seulement la première),
pour que l'utilisateur corrige son fichier en une seule fois.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from itertools import pairwise

from pydantic import ValidationError

from backend.app.imports.lecteurs import LigneBrute
from backend.app.models.config import ConfigEtats, Configuration, FormatFichier
from backend.app.models.domaine import ConsommationPoste, PeriodeEtat, SourcePeriode, Transit


def lire_date(texte: str, format_date: str) -> datetime:
    """Convertit un texte en date selon le format ``strptime`` du fichier."""
    try:
        return datetime.strptime(texte, format_date)
    except ValueError as erreur:
        raise ValueError(f"date invalide {texte!r} (format attendu : {format_date})") from erreur


def lire_nombre(texte: str, decimal: str) -> float:
    """Convertit un texte en nombre, avec le séparateur décimal du fichier."""
    try:
        return float(texte.replace(decimal, ".") if decimal != "." else texte)
    except ValueError as erreur:
        raise ValueError(f"nombre invalide {texte!r}") from erreur


def traduire_etat(valeur: str, format_fichier: FormatFichier, etats: ConfigEtats) -> str:
    """Traduit la valeur d'état du fichier en état de l'application (sans tenir compte de la casse).

    Une valeur qui est déjà un état de l'application est acceptée telle quelle.
    """
    correspondances = {cle.upper(): etat for cle, etat in format_fichier.valeurs_etat.items()}
    etat = correspondances.get(valeur.upper())
    if etat is None and valeur in etats.etats:
        etat = valeur
    if etat is None:
        attendues = sorted(correspondances) or sorted(etats.etats)
        raise ValueError(f"état inconnu {valeur!r} (valeurs attendues : {', '.join(attendues)})")
    return etat


def _message(erreur: ValueError) -> str:
    if isinstance(erreur, ValidationError):
        return "; ".join(str(e["msg"]).removeprefix("Value error, ") for e in erreur.errors())
    return str(erreur)


def convertir_periodes(
    lignes: Sequence[LigneBrute],
    format_fichier: FormatFichier,
    configuration: Configuration,
    source: SourcePeriode,
) -> tuple[list[PeriodeEtat], list[str]]:
    """Convertit des lignes brutes en périodes d'état.

    Returns:
        Les périodes valides et la liste des erreurs (« ligne N : problème »).
    """
    periodes: list[PeriodeEtat] = []
    erreurs: list[str] = []
    for ligne in lignes:
        valeurs = ligne.valeurs
        try:
            if valeurs["ligne_id"] not in configuration.reseau.lignes_par_id:
                raise ValueError(f"ligne inconnue {valeurs['ligne_id']!r}")
            fin = valeurs.get("fin")
            periodes.append(
                PeriodeEtat(
                    ligne_id=valeurs["ligne_id"],
                    debut=lire_date(valeurs["debut"], format_fichier.format_date),
                    fin=lire_date(fin, format_fichier.format_date) if fin else None,
                    etat=traduire_etat(valeurs["etat"], format_fichier, configuration.etats),
                    annotation=valeurs.get("annotation") or None,
                    reference=valeurs.get("reference") or None,
                    source=source,
                )
            )
        except ValueError as erreur:  # inclut les ValidationError de Pydantic
            erreurs.append(f"ligne {ligne.numero} : {_message(erreur)}")
    return periodes, erreurs


def convertir_transits(
    lignes: Sequence[LigneBrute], format_fichier: FormatFichier, configuration: Configuration
) -> tuple[list[Transit], list[str]]:
    """Convertit des lignes brutes en mesures de transit (mêmes conventions que les périodes)."""
    transits: list[Transit] = []
    erreurs: list[str] = []
    for ligne in lignes:
        valeurs = ligne.valeurs
        try:
            if valeurs["ligne_id"] not in configuration.reseau.lignes_par_id:
                raise ValueError(f"ligne inconnue {valeurs['ligne_id']!r}")
            transits.append(
                Transit(
                    ligne_id=valeurs["ligne_id"],
                    horodatage=lire_date(valeurs["horodatage"], format_fichier.format_date),
                    valeur_mw=lire_nombre(valeurs["valeur_mw"], format_fichier.decimal),
                )
            )
        except ValueError as erreur:
            erreurs.append(f"ligne {ligne.numero} : {_message(erreur)}")
    return transits, erreurs


def convertir_consommations(
    lignes: Sequence[LigneBrute], format_fichier: FormatFichier, configuration: Configuration
) -> tuple[list[ConsommationPoste], list[str]]:
    """Convertit des lignes brutes en consommations hebdomadaires des postes."""
    consommations: list[ConsommationPoste] = []
    erreurs: list[str] = []
    for ligne in lignes:
        valeurs = ligne.valeurs
        try:
            if valeurs["poste_id"] not in configuration.reseau.postes_par_id:
                raise ValueError(f"poste inconnu {valeurs['poste_id']!r}")
            semaine = lire_nombre(valeurs["semaine"], format_fichier.decimal)
            if not semaine.is_integer():
                raise ValueError(f"semaine invalide {valeurs['semaine']!r}")
            consommations.append(
                ConsommationPoste(
                    poste_id=valeurs["poste_id"],
                    semaine=int(semaine),
                    valeur_mw=lire_nombre(valeurs["valeur_mw"], format_fichier.decimal),
                )
            )
        except ValueError as erreur:
            erreurs.append(f"ligne {ligne.numero} : {_message(erreur)}")
    return consommations, erreurs


def detecter_chevauchements(periodes: Sequence[PeriodeEtat]) -> list[str]:
    """Avertissements pour les périodes d'une même ligne qui se chevauchent.

    Ce n'est pas une erreur : à un instant donné, la période la plus récente l'emporte.
    """
    par_ligne: dict[str, list[PeriodeEtat]] = defaultdict(list)
    for periode in periodes:
        par_ligne[periode.ligne_id].append(periode)

    avertissements: list[str] = []
    for ligne_id, liste in sorted(par_ligne.items()):
        liste.sort(key=lambda p: p.debut)
        for precedente, suivante in pairwise(liste):
            if precedente.fin is None or precedente.fin > suivante.debut:
                avertissements.append(
                    f"{ligne_id} : la période du {precedente.debut:%d/%m/%Y %H:%M} chevauche "
                    f"celle du {suivante.debut:%d/%m/%Y %H:%M} (la plus récente l'emporte)."
                )
    return avertissements
