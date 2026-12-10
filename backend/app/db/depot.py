"""Requêtes SQL : périodes d'état des lignes, transits et journal des imports.

Toutes les requêtes sont paramétrées : aucune valeur n'est insérée dans le texte
SQL (protection contre l'injection SQL). Les conversions entre ``datetime``
(Python) et texte ISO 8601 (SQLite) sont faites ici : le reste du code ne
manipule que des objets métier.

Les fonctions d'écriture ne valident pas la transaction : voir :mod:`connexion`.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import datetime, timedelta

from backend.app.models.api import ContenuScenario, ScenarioSauvegarde
from backend.app.models.domaine import (
    ConsommationPoste,
    ContrainteTexte,
    EntreeJournalImport,
    PeriodeEtat,
    Source,
    Transit,
)


def date_vers_texte(instant: datetime) -> str:
    """Convertit une date en texte de stockage : ISO 8601 à la seconde."""
    return instant.replace(microsecond=0).isoformat(timespec="seconds")


def texte_vers_date(texte: str | None) -> datetime | None:
    """Convertit un texte de stockage en date (None si vide)."""
    return datetime.fromisoformat(texte) if texte else None


def _vers_periode(ligne: sqlite3.Row) -> PeriodeEtat:
    return PeriodeEtat(
        ligne_id=ligne["ligne_id"],
        debut=datetime.fromisoformat(ligne["debut"]),
        fin=texte_vers_date(ligne["fin"]),
        etat=ligne["etat"],
        annotation=ligne["annotation"],
        reference=ligne["reference"],
        source=Source(ligne["source"]),
    )


# =============================================================================
# Périodes d'état
# =============================================================================


def lire_periodes_contenant(connexion: sqlite3.Connection, instant: datetime) -> list[PeriodeEtat]:
    """Périodes de toutes sources qui contiennent l'instant (``debut <= instant < fin``)."""
    lignes = connexion.execute(
        """
        SELECT ligne_id, debut, fin, etat, annotation, reference, source
        FROM etats_lignes
        WHERE debut <= :t AND (fin IS NULL OR fin > :t)
        ORDER BY ligne_id, debut
        """,
        {"t": date_vers_texte(instant)},
    ).fetchall()
    return [_vers_periode(ligne) for ligne in lignes]


def lire_periodes_chevauchant(
    connexion: sqlite3.Connection, debut: datetime, fin: datetime
) -> list[PeriodeEtat]:
    """Périodes de toutes sources qui intersectent l'intervalle ``[debut, fin[``."""
    lignes = connexion.execute(
        """
        SELECT ligne_id, debut, fin, etat, annotation, reference, source
        FROM etats_lignes
        WHERE debut < :fin AND (fin IS NULL OR fin > :debut)
        ORDER BY debut, ligne_id
        """,
        {"debut": date_vers_texte(debut), "fin": date_vers_texte(fin)},
    ).fetchall()
    return [_vers_periode(ligne) for ligne in lignes]


def enregistrer_periodes(
    connexion: sqlite3.Connection, periodes: Iterable[PeriodeEtat], *, importe_le: datetime
) -> int:
    """Ajoute des périodes, ou met à jour celles qui existent (clé : ligne, début, source).

    Returns:
        Le nombre de périodes traitées.
    """
    valeurs = [
        {
            "ligne_id": p.ligne_id,
            "debut": date_vers_texte(p.debut),
            "fin": date_vers_texte(p.fin) if p.fin else None,
            "etat": p.etat,
            "annotation": p.annotation,
            "reference": p.reference,
            "source": p.source.value,
            "importe_le": date_vers_texte(importe_le),
        }
        for p in periodes
    ]
    connexion.executemany(
        """
        INSERT INTO etats_lignes
            (ligne_id, debut, fin, etat, annotation, reference, source, importe_le)
        VALUES (:ligne_id, :debut, :fin, :etat, :annotation, :reference, :source, :importe_le)
        ON CONFLICT (ligne_id, debut, source) DO UPDATE SET
            fin = excluded.fin, etat = excluded.etat, annotation = excluded.annotation,
            reference = excluded.reference, importe_le = excluded.importe_le
        """,
        valeurs,
    )
    return len(valeurs)


def supprimer_periodes(connexion: sqlite3.Connection, source: Source) -> int:
    """Supprime toutes les périodes d'une source. Renvoie le nombre de lignes supprimées."""
    curseur = connexion.execute("DELETE FROM etats_lignes WHERE source = ?", (source.value,))
    return curseur.rowcount


def lire_bornes_periodes(connexion: sqlite3.Connection) -> tuple[datetime | None, datetime | None]:
    """Première date de début et dernière date connue (fin, ou début si en cours)."""
    ligne = connexion.execute(
        "SELECT MIN(debut) AS debut, MAX(COALESCE(fin, debut)) AS fin FROM etats_lignes"
    ).fetchone()
    return texte_vers_date(ligne["debut"]), texte_vers_date(ligne["fin"])


def compter_periodes(connexion: sqlite3.Connection) -> dict[str, int]:
    """Nombre de périodes enregistrées par source."""
    lignes = connexion.execute(
        "SELECT source, COUNT(*) AS nb FROM etats_lignes GROUP BY source"
    ).fetchall()
    return {ligne["source"]: ligne["nb"] for ligne in lignes}


# =============================================================================
# Transits
# =============================================================================


def enregistrer_transits(connexion: sqlite3.Connection, transits: Iterable[Transit]) -> int:
    """Ajoute des mesures de transit, ou remplace celles qui existent (clé : ligne, horodatage)."""
    valeurs = [
        {
            "ligne_id": t.ligne_id,
            "horodatage": date_vers_texte(t.horodatage),
            "valeur_mw": t.valeur_mw,
        }
        for t in transits
    ]
    connexion.executemany(
        """
        INSERT INTO transits (ligne_id, horodatage, valeur_mw)
        VALUES (:ligne_id, :horodatage, :valeur_mw)
        ON CONFLICT (ligne_id, horodatage) DO UPDATE SET valeur_mw = excluded.valeur_mw
        """,
        valeurs,
    )
    return len(valeurs)


def lire_transits_a(
    connexion: sqlite3.Connection, instant: datetime, validite: timedelta
) -> list[Transit]:
    """Dernière mesure de chaque ligne dans la fenêtre ``]instant - validite, instant]``."""
    lignes = connexion.execute(
        """
        SELECT t.ligne_id, t.horodatage, t.valeur_mw
        FROM transits AS t
        JOIN (
            SELECT ligne_id, MAX(horodatage) AS horodatage
            FROM transits
            WHERE horodatage <= :t AND horodatage > :debut
            GROUP BY ligne_id
        ) AS derniere USING (ligne_id, horodatage)
        ORDER BY t.ligne_id
        """,
        {"t": date_vers_texte(instant), "debut": date_vers_texte(instant - validite)},
    ).fetchall()
    return [
        Transit(
            ligne_id=ligne["ligne_id"],
            horodatage=datetime.fromisoformat(ligne["horodatage"]),
            valeur_mw=ligne["valeur_mw"],
        )
        for ligne in lignes
    ]


def lire_bornes_transits(connexion: sqlite3.Connection) -> tuple[datetime | None, datetime | None]:
    """Première et dernière mesure de transit disponibles."""
    ligne = connexion.execute(
        "SELECT MIN(horodatage) AS debut, MAX(horodatage) AS fin FROM transits"
    ).fetchone()
    return texte_vers_date(ligne["debut"]), texte_vers_date(ligne["fin"])


def parcourir_transits(
    connexion: sqlite3.Connection, debut: datetime, fin: datetime
) -> Iterable[Transit]:
    """Parcourt les mesures d'une période dans l'ordre des dates, par ligne."""
    for ligne in connexion.execute(
        """
        SELECT ligne_id, horodatage, valeur_mw FROM transits
        WHERE horodatage >= ? AND horodatage < ?
        ORDER BY ligne_id, horodatage
        """,
        (date_vers_texte(debut), date_vers_texte(fin)),
    ):
        yield Transit(
            ligne_id=ligne["ligne_id"],
            horodatage=datetime.fromisoformat(ligne["horodatage"]),
            valeur_mw=ligne["valeur_mw"],
        )


# =============================================================================
# Contraintes textuelles et consommations
# =============================================================================


def enregistrer_contraintes_texte(
    connexion: sqlite3.Connection, contraintes: Iterable[ContrainteTexte]
) -> int:
    """Ajoute ou remplace des textes de contraintes (clé : ligne, numéro)."""
    valeurs = [c.model_dump() for c in contraintes]
    connexion.executemany(
        """
        INSERT INTO contraintes_lignes (ligne_id, numero, texte) VALUES (:ligne_id, :numero, :texte)
        ON CONFLICT (ligne_id, numero) DO UPDATE SET texte = excluded.texte
        """,
        valeurs,
    )
    return len(valeurs)


def lire_contraintes_texte(connexion: sqlite3.Connection) -> dict[str, list[ContrainteTexte]]:
    """Textes de contraintes regroupés par ligne, dans l'ordre de leur numéro."""
    textes: dict[str, list[ContrainteTexte]] = {}
    for ligne in connexion.execute(
        "SELECT ligne_id, numero, texte FROM contraintes_lignes ORDER BY ligne_id, numero"
    ):
        textes.setdefault(ligne["ligne_id"], []).append(ContrainteTexte(**dict(ligne)))
    return textes


def enregistrer_consommations(
    connexion: sqlite3.Connection, consommations: Iterable[ConsommationPoste]
) -> int:
    """Ajoute ou remplace des consommations hebdomadaires (clé : poste, semaine)."""
    valeurs = [c.model_dump() for c in consommations]
    connexion.executemany(
        """
        INSERT INTO consommations_postes (poste_id, semaine, valeur_mw)
        VALUES (:poste_id, :semaine, :valeur_mw)
        ON CONFLICT (poste_id, semaine) DO UPDATE SET valeur_mw = excluded.valeur_mw
        """,
        valeurs,
    )
    return len(valeurs)


def lire_consommations_semaine(connexion: sqlite3.Connection, semaine: int) -> dict[str, float]:
    """Consommation de référence de chaque poste pour une semaine (1 à 53)."""
    lignes = connexion.execute(
        "SELECT poste_id, valeur_mw FROM consommations_postes WHERE semaine = ?", (semaine,)
    )
    return {ligne["poste_id"]: ligne["valeur_mw"] for ligne in lignes}


def lire_consommations(connexion: sqlite3.Connection) -> list[ConsommationPoste]:
    """Profils hebdomadaires renseignés, avec les valeurs manquantes laissées absentes."""
    lignes = connexion.execute(
        "SELECT poste_id, semaine, valeur_mw FROM consommations_postes ORDER BY semaine, poste_id"
    )
    return [ConsommationPoste(**dict(ligne)) for ligne in lignes]


# =============================================================================
# Journal des imports
# =============================================================================


def journaliser_import(
    connexion: sqlite3.Connection,
    *,
    type_import: str,
    fichier: str,
    format_fichier: str,
    nb_enregistrements: int,
    importe_le: datetime,
) -> None:
    """Ajoute une entrée au journal des imports."""
    connexion.execute(
        """
        INSERT INTO journal_imports (type_import, fichier, format, nb_enregistrements, importe_le)
        VALUES (?, ?, ?, ?, ?)
        """,
        (type_import, fichier, format_fichier, nb_enregistrements, date_vers_texte(importe_le)),
    )


def lire_journal_imports(
    connexion: sqlite3.Connection, limite: int = 20
) -> list[EntreeJournalImport]:
    """Derniers imports, du plus récent au plus ancien."""
    lignes = connexion.execute(
        """
        SELECT type_import, fichier, format, nb_enregistrements, importe_le
        FROM journal_imports ORDER BY id DESC LIMIT ?
        """,
        (limite,),
    ).fetchall()
    return [
        EntreeJournalImport(
            type_import=ligne["type_import"],
            fichier=ligne["fichier"],
            format=ligne["format"],
            nb_enregistrements=ligne["nb_enregistrements"],
            importe_le=datetime.fromisoformat(ligne["importe_le"]),
        )
        for ligne in lignes
    ]


# =============================================================================
# Scénarios de simulation sauvegardés
# =============================================================================


def _vers_scenario(ligne: sqlite3.Row) -> ScenarioSauvegarde:
    return ScenarioSauvegarde(
        id=ligne["id"],
        nom=ligne["nom"],
        instant=datetime.fromisoformat(ligne["instant"]),
        cree_le=datetime.fromisoformat(ligne["cree_le"]),
        scenario=ContenuScenario.model_validate_json(ligne["contenu"]),
    )


def enregistrer_scenario(
    connexion: sqlite3.Connection,
    nom: str,
    instant: datetime,
    scenario: ContenuScenario,
    cree_le: datetime,
) -> ScenarioSauvegarde:
    """Enregistre un scénario et le renvoie avec son identifiant."""
    curseur = connexion.execute(
        "INSERT INTO scenarios (nom, instant, contenu, cree_le) VALUES (?, ?, ?, ?)",
        (nom, date_vers_texte(instant), scenario.model_dump_json(), date_vers_texte(cree_le)),
    )
    return ScenarioSauvegarde(
        id=int(curseur.lastrowid or 0),
        nom=nom,
        instant=instant.replace(microsecond=0),
        cree_le=cree_le.replace(microsecond=0),
        scenario=scenario,
    )


def lire_scenarios(connexion: sqlite3.Connection) -> list[ScenarioSauvegarde]:
    """Scénarios sauvegardés, du plus récent au plus ancien."""
    lignes = connexion.execute("SELECT * FROM scenarios ORDER BY cree_le DESC, id DESC")
    return [_vers_scenario(ligne) for ligne in lignes]


def lire_scenario(connexion: sqlite3.Connection, scenario_id: int) -> ScenarioSauvegarde | None:
    """Un scénario sauvegardé, ou None s'il n'existe pas."""
    ligne = connexion.execute("SELECT * FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
    return _vers_scenario(ligne) if ligne else None


def compter_scenarios(connexion: sqlite3.Connection) -> int:
    """Nombre de scénarios sauvegardés."""
    return int(connexion.execute("SELECT COUNT(*) FROM scenarios").fetchone()[0])


def supprimer_scenario(connexion: sqlite3.Connection, scenario_id: int) -> bool:
    """Supprime un scénario ; False s'il n'existait pas."""
    return connexion.execute("DELETE FROM scenarios WHERE id = ?", (scenario_id,)).rowcount > 0
