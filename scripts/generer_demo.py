"""Génère le jeu de données de démonstration ANONYMISÉ (entièrement fictif).

Trois fichiers CSV sont écrits dans data/demo/, aux formats décrits par
config/imports.yaml (ils sont donc toujours importables tels quels) :

* historique_etats.csv  : ~3 mois d'historique des états de lignes, avant la date de référence ;
* programme_travaux.csv : ~2 mois de travaux prévus, à partir de la date de référence ;
* transits.csv          : transits horaires (MW) sur la période historique ;
* consommations_postes.csv : consommation de référence des postes par semaine (MW).

Le jeu combine des scénarios remarquables, placés à dates fixes autour de la
date de référence pour une démonstration reproductible, et des travaux tirés au
hasard (même graine = mêmes fichiers).

Usage (depuis la racine du dépôt) :
    python scripts/generer_demo.py                       # référence : aujourd'hui à 00:00
    python scripts/generer_demo.py --reference 2026-12-11 --graine 7
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du dépôt

import argparse
import csv
import math
import random
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from backend.app.chemins import DOSSIER_DEMO
from backend.app.models.config import Configuration, FormatFichier, TypeImport
from scripts._commun import charger_configuration_ou_quitter, configurer_console

#: Nom du fichier produit pour chaque type d'import.
FICHIERS_DEMO: dict[TypeImport, str] = {
    "historique": "historique_etats.csv",
    "travaux": "programme_travaux.csv",
    "transits": "transits.csv",
    "consommations": "consommations_postes.csv",
}

#: Consommation moyenne (MW) des postes qui alimentent la distribution (valeurs fictives).
CONSOMMATIONS_DE_BASE: dict[str, float] = {
    "P01": 13.0,
    "P03": 34.0,
    "P04": 21.0,
    "P05": 25.0,
    "P07": 16.0,
    "P08": 23.0,
    "P12": 9.5,
}

JOURS_HISTORIQUE = 92
JOURS_PREVISION = 61
GRAINE_PAR_DEFAUT = 2026

TRAVAUX_COURTS = [
    "Remplacement de chaînes d'isolateurs",
    "Peinture de pylônes",
    "Élagage de la tranchée forestière",
    "Maintenance du disjoncteur de départ",
    "Contrôle et resserrage des connexions",
    "Inspection thermographique rapprochée",
    "Remplacement de balises avifaune",
]
TRAVAUX_LONGS = [
    "Remplacement du câble de garde (fibre optique)",
    "Réfection des fondations d'un pylône",
    "Mise à niveau du contrôle-commande",
    "Renforcement d'un pylône d'angle",
]
REGIMES_SPECIAUX = [
    "Réenclenchement automatique désactivé",
    "Surveillance renforcée : épisode venteux",
    "Limitation thermique : forte chaleur",
    "Régime spécial d'exploitation pour essais",
]


@dataclass(frozen=True)
class Chantier:
    """Intervention fictive sur une ligne : consignation ou état spécial."""

    ligne_id: str
    debut: datetime
    fin: datetime
    etat: str
    libelle: str

    def chevauche(self, autre: Chantier) -> bool:
        """Les deux intervalles ont-ils une partie commune ?"""
        return self.debut < autre.fin and autre.debut < self.fin


@dataclass(frozen=True)
class JeuDemo:
    """Enregistrements produits, indexés par champ de l'application (ligne_id, debut…)."""

    historique: list[dict[str, object]]
    travaux: list[dict[str, object]]
    transits: list[dict[str, object]]
    consommations: list[dict[str, object]]


# =============================================================================
# Chantiers
# =============================================================================


#: Scénarios remarquables, placés autour de la date de référence :
#: (ligne, début, fin, état, libellé), début et fin en (jours de décalage, heure).
SCENARIOS: list[tuple[str, tuple[int, int], tuple[int, int], str, str]] = [
    # En cours « maintenant » : SIROCCO alimenté en antenne + limitation sur L02.
    ("L03", (-1, 8), (2, 17), "consignee", "Remplacement de chaînes d'isolateurs"),
    # À venir : perte de l'interconnexion (contrainte critique).
    ("L12", (5, 7), (6, 19), "consignee", "Maintenance de l'atterrage sous-marin"),
    # À venir : double ouverture à l'ouest (règle R06 + deux postes en antenne).
    ("L05", (12, 8), (12, 17), "consignee", "Remplacement d'un pylône d'angle"),
    ("L15", (12, 8), (12, 17), "consignee", "Raccordement provisoire d'un pylône"),
    # À venir : dorsale nord indisponible plusieurs jours (reports de charge).
    ("L08", (20, 7), (23, 18), "consignee", "Remplacement du câble de garde"),
    # Passé : antenne du cap nord ouverte (poste hors tension).
    ("L11", (-20, 8), (-20, 16), "consignee", "Réfection des fondations d'un pylône"),
    # Passé : régime spécial sur la dorsale sud-ouest.
    ("L09", (-35, 6), (-33, 18), "special", "Réenclenchement désactivé pour essais"),
    # Passé : centrale hydraulique isolée.
    ("L13", (-50, 8), (-48, 17), "consignee", "Révision du poste de la centrale"),
    # Passé récent : élagage (SIROCCO en antenne pendant la journée).
    ("L02", (-8, 8), (-8, 17), "consignee", "Élagage de la tranchée forestière"),
]


def scenarios_remarquables(reference: datetime) -> list[Chantier]:
    """Situations à montrer en démonstration, à dates fixes autour de la référence."""

    def instant(decalage: tuple[int, int]) -> datetime:
        jours, heure = decalage
        return reference + timedelta(days=jours, hours=heure)

    return [
        Chantier(ligne, instant(debut), instant(fin), etat, libelle)
        for ligne, debut, fin, etat, libelle in SCENARIOS
    ]


def _tirer_chantier(alea: random.Random, ligne_id: str, debut: datetime, nb_jours: int) -> Chantier:
    """Tire un chantier plausible : jour ouvré, horaires de journée."""
    jour = (debut + timedelta(days=alea.randrange(nb_jours))).date()
    if jour.weekday() >= 5:  # pas de travaux le week-end
        jour += timedelta(days=7 - jour.weekday())
    tirage = alea.random()
    if tirage < 0.6:  # intervention d'une journée
        ouverture = datetime.combine(jour, time(alea.choice([7, 8, 9])))
        fermeture = ouverture.replace(hour=alea.choice([16, 17, 18]))
        return Chantier(ligne_id, ouverture, fermeture, "consignee", alea.choice(TRAVAUX_COURTS))
    if tirage < 0.85:  # chantier de plusieurs jours, ligne consignée en continu
        ouverture = datetime.combine(jour, time(8))
        fermeture = datetime.combine(jour + timedelta(days=alea.randint(1, 3)), time(17))
        return Chantier(ligne_id, ouverture, fermeture, "consignee", alea.choice(TRAVAUX_LONGS))
    ouverture = datetime.combine(jour, time(alea.randrange(24)))  # état spécial
    fermeture = ouverture + timedelta(hours=alea.choice([6, 12, 24, 48, 72]))
    return Chantier(ligne_id, ouverture, fermeture, "special", alea.choice(REGIMES_SPECIAUX))


def _compatible(candidat: Chantier, existants: Iterable[Chantier]) -> bool:
    """Pas deux chantiers sur la même ligne en même temps, une seule consignation à la fois.

    Les scénarios remarquables gardent ainsi l'exclusivité des situations multiples.
    """
    for autre in existants:
        if not candidat.chevauche(autre):
            continue
        if autre.ligne_id == candidat.ligne_id:
            return False
        if candidat.etat == "consignee" and autre.etat == "consignee":
            return False
    return True


def chantiers_aleatoires(
    alea: random.Random,
    configuration: Configuration,
    debut: datetime,
    fin: datetime,
    existants: list[Chantier],
) -> list[Chantier]:
    """Une à trois interventions par ligne, réparties sur toute la période."""
    nb_jours = (fin - debut).days
    retenus: list[Chantier] = []
    for ligne in configuration.reseau.lignes:
        for _ in range(alea.randint(1, 3)):
            for _essai in range(60):
                candidat = _tirer_chantier(alea, ligne.id, debut, nb_jours)
                if candidat.fin <= fin and _compatible(candidat, [*existants, *retenus]):
                    retenus.append(candidat)
                    break
    return retenus


# =============================================================================
# Transits
# =============================================================================


def profil_journalier(instant: datetime) -> float:
    """Facteur de charge (≈ 0,5 à 0,9) : creux de nuit, pics de midi et du soir, week-end allégé."""
    heure = instant.hour + instant.minute / 60
    midi = math.exp(-((heure - 12) ** 2) / 18)
    soir = math.exp(-((heure - 19.5) ** 2) / 6)
    semaine = 0.9 if instant.weekday() >= 5 else 1.0
    return (0.55 + 0.30 * midi + 0.35 * soir) * semaine


def generer_transits(
    alea: random.Random,
    configuration: Configuration,
    chantiers: list[Chantier],
    debut: datetime,
    fin: datetime,
) -> Iterator[dict[str, object]]:
    """Transits horaires : nuls si la ligne est consignée, majorés si une voisine l'est."""
    lignes = configuration.reseau.lignes
    base = {
        ligne.id: alea.choice([-1, 1])
        * (alea.uniform(50, 110) if ligne.tension_kv >= 150 else alea.uniform(12, 45))
        for ligne in lignes
    }
    voisines = {
        ligne.id: {
            autre.id
            for autre in lignes
            if autre.id != ligne.id
            and {autre.poste_a, autre.poste_b} & {ligne.poste_a, ligne.poste_b}
        }
        for ligne in lignes
    }
    consignations = [c for c in chantiers if c.etat == "consignee"]

    instant = debut
    while instant < fin:
        ouvertes = {c.ligne_id for c in consignations if c.debut <= instant < c.fin}
        facteur = profil_journalier(instant)
        for ligne in lignes:
            if ligne.id in ouvertes:
                valeur = 0.0
            else:
                report = 1 + 0.25 * len(voisines[ligne.id] & ouvertes)
                valeur = base[ligne.id] * facteur * report * (1 + alea.gauss(0, 0.04))
            yield {"ligne_id": ligne.id, "horodatage": instant, "valeur_mw": round(valeur, 1)}
        instant += timedelta(hours=1)


def generer_consommations(alea: random.Random) -> list[dict[str, object]]:
    """Consommation hebdomadaire : plus forte en hiver (pic vers la semaine 3)."""
    return [
        {
            "poste_id": poste,
            "semaine": semaine,
            "valeur_mw": round(
                base
                * (1 + 0.2 * math.cos(2 * math.pi * (semaine - 3) / 52))
                * (1 + alea.gauss(0, 0.02)),
                1,
            ),
        }
        for poste, base in CONSOMMATIONS_DE_BASE.items()
        for semaine in range(1, 53)
    ]


# =============================================================================
# Assemblage et écriture
# =============================================================================


def generer_jeu_demo(configuration: Configuration, reference: datetime, graine: int) -> JeuDemo:
    """Construit le jeu de démonstration (sans rien écrire sur le disque)."""
    alea = random.Random(graine)
    debut = reference - timedelta(days=JOURS_HISTORIQUE)
    fin = reference + timedelta(days=JOURS_PREVISION)

    scenarios = scenarios_remarquables(reference)
    chantiers = scenarios + chantiers_aleatoires(alea, configuration, debut, fin, scenarios)
    chantiers.sort(key=lambda c: (c.debut, c.ligne_id))

    historique: list[dict[str, object]] = []
    travaux: list[dict[str, object]] = []
    for numero, chantier in enumerate(chantiers, start=1):
        if chantier.debut < reference:
            # L'historique ne connaît pas encore la fin d'un chantier en cours.
            fin_connue = chantier.fin if chantier.fin <= reference else None
            historique.append(_enregistrement(chantier, fin_connue))
        if chantier.fin > reference:
            travaux.append(
                {**_enregistrement(chantier, chantier.fin), "reference": f"TRV-{numero:04d}"}
            )

    historiques = [c for c in chantiers if c.debut < reference]
    transits = list(generer_transits(alea, configuration, historiques, debut, reference))
    return JeuDemo(
        historique=historique,
        travaux=travaux,
        transits=transits,
        consommations=generer_consommations(alea),
    )


def _enregistrement(chantier: Chantier, fin: datetime | None) -> dict[str, object]:
    return {
        "ligne_id": chantier.ligne_id,
        "debut": chantier.debut,
        "fin": fin,
        "etat": chantier.etat,
        "annotation": chantier.libelle,
    }


def ecrire_csv(
    chemin: Path, format_fichier: FormatFichier, enregistrements: Iterable[dict[str, object]]
) -> None:
    """Écrit des enregistrements au format décrit dans imports.yaml (colonnes, dates, états)."""
    # Correspondance inverse : état de l'application → première valeur du fichier qui le désigne.
    valeurs_fichier: dict[str, str] = {}
    for valeur, etat in format_fichier.valeurs_etat.items():
        valeurs_fichier.setdefault(etat, valeur)

    def formater(champ: str, valeur: object) -> str:
        if valeur is None:
            return ""
        if isinstance(valeur, datetime):
            return valeur.strftime(format_fichier.format_date)
        if isinstance(valeur, float):
            return str(valeur).replace(".", format_fichier.decimal)
        if champ == "etat":
            return valeurs_fichier.get(str(valeur), str(valeur))
        return str(valeur)

    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding=format_fichier.encodage, newline="") as fichier:
        ecrivain = csv.writer(
            fichier, delimiter=format_fichier.separateur, lineterminator="\n"
        )
        ecrivain.writerow(format_fichier.colonnes.values())
        for enregistrement in enregistrements:
            ecrivain.writerow(
                formater(champ, enregistrement.get(champ)) for champ in format_fichier.colonnes
            )


def ecrire_jeu_demo(jeu: JeuDemo, configuration: Configuration, dossier: Path) -> dict[str, Path]:
    """Écrit les trois fichiers du jeu de démonstration ; renvoie leurs chemins."""
    contenus: dict[TypeImport, list[dict[str, object]]] = {
        "historique": jeu.historique,
        "travaux": jeu.travaux,
        "transits": jeu.transits,
        "consommations": jeu.consommations,
    }
    chemins: dict[str, Path] = {}
    for type_import, enregistrements in contenus.items():
        nom_format = configuration.imports.par_defaut[type_import]
        chemins[type_import] = dossier / FICHIERS_DEMO[type_import]
        ecrire_csv(chemins[type_import], configuration.imports.formats[nom_format], enregistrements)
    return chemins


def reference_par_defaut() -> datetime:
    """Aujourd'hui à 00:00 (heure locale)."""
    return datetime.combine(date.today(), time.min)


def main(arguments: list[str] | None = None) -> int:
    """Point d'entrée du script."""
    configurer_console()
    analyseur = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    analyseur.add_argument(
        "--reference",
        type=datetime.fromisoformat,
        default=reference_par_defaut(),
        help="date de référence (fin de l'historique, début du prévisionnel), ex. 2026-12-11",
    )
    analyseur.add_argument("--graine", type=int, default=GRAINE_PAR_DEFAUT, help="graine aléatoire")
    analyseur.add_argument("--sortie", type=Path, default=DOSSIER_DEMO, help="dossier de sortie")
    options = analyseur.parse_args(arguments)

    configuration = charger_configuration_ou_quitter()
    jeu = generer_jeu_demo(configuration, options.reference, options.graine)
    chemins = ecrire_jeu_demo(jeu, configuration, options.sortie)
    print(f"Jeu de démonstration généré (référence {options.reference:%d/%m/%Y %H:%M}) :")
    print(f"  {chemins['historique']} : {len(jeu.historique)} périodes")
    print(f"  {chemins['travaux']} : {len(jeu.travaux)} travaux prévus")
    print(f"  {chemins['transits']} : {len(jeu.transits)} mesures horaires")
    print(f"  {chemins['consommations']} : {len(jeu.consommations)} consommations hebdomadaires")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
