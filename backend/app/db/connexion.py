"""Connexion à la base SQLite, création du schéma et synchronisation du référentiel.

Gestion des transactions : les fonctions d'écriture du module :mod:`depot` ne
valident pas elles-mêmes. L'appelant encadre une opération complète avec
``with connexion:`` (validation si tout réussit, annulation sinon).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from backend.app.models.config import ConfigReseau

#: Script de création des tables (idempotent).
FICHIER_SCHEMA = Path(__file__).with_name("schema.sql")

#: Valeur spéciale de sqlite3 pour une base en mémoire (tests).
BASE_EN_MEMOIRE = ":memory:"


def ouvrir_connexion(chemin: Path | str) -> sqlite3.Connection:
    """Ouvre une connexion : lignes accessibles par nom de colonne, clés étrangères actives.

    ``check_same_thread=False`` : FastAPI peut créer la connexion et l'utiliser dans
    deux fils d'exécution différents au cours d'une même requête. Chaque requête HTTP
    a sa propre connexion : elle n'est jamais partagée en parallèle.
    """
    if str(chemin) != BASE_EN_MEMOIRE:
        Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    connexion = sqlite3.connect(chemin, check_same_thread=False)
    connexion.row_factory = sqlite3.Row
    connexion.execute("PRAGMA foreign_keys = ON")
    return connexion


@contextmanager
def connexion_base(chemin: Path | str) -> Iterator[sqlite3.Connection]:
    """Connexion fermée automatiquement à la sortie du bloc ``with``."""
    connexion = ouvrir_connexion(chemin)
    try:
        yield connexion
    finally:
        connexion.close()


def creer_schema(connexion: sqlite3.Connection) -> None:
    """Crée les tables et index manquants (sans effet sur les tables existantes)."""
    connexion.executescript(FICHIER_SCHEMA.read_text(encoding="utf-8"))


def synchroniser_referentiel(connexion: sqlite3.Connection, reseau: ConfigReseau) -> None:
    """Recopie postes, lignes et transformateurs de ``reseau.yaml`` dans la base.

    Mise à jour par « upsert » : les ouvrages existants sont mis à jour, les nouveaux
    ajoutés. Un ouvrage retiré du YAML reste en base (l'historique y fait référence)
    mais n'est plus affiché, puisque l'application lit la topologie dans le YAML.
    """
    with connexion:
        connexion.executemany(
            """
            INSERT INTO postes (id, nom, type, tension_kv, x, y)
            VALUES (:id, :nom, :type, :tension_kv, :x, :y)
            ON CONFLICT (id) DO UPDATE SET
                nom = excluded.nom, type = excluded.type, tension_kv = excluded.tension_kv,
                x = excluded.x, y = excluded.y
            """,
            [
                poste.model_dump(include={"id", "nom", "type", "tension_kv", "x", "y"})
                for poste in reseau.postes
            ],
        )
        connexion.executemany(
            """
            INSERT INTO lignes (id, nom, poste_a, poste_b, tension_kv)
            VALUES (:id, :nom, :poste_a, :poste_b, :tension_kv)
            ON CONFLICT (id) DO UPDATE SET
                nom = excluded.nom, poste_a = excluded.poste_a, poste_b = excluded.poste_b,
                tension_kv = excluded.tension_kv
            """,
            [
                ligne.model_dump(include={"id", "nom", "poste_a", "poste_b", "tension_kv"})
                for ligne in reseau.lignes
            ],
        )
        connexion.executemany(
            """
            INSERT INTO transformateurs
                (id, poste_id, nom, primaire_kv, secondaire_kv, puissance_mva)
            VALUES (:id, :poste_id, :nom, :primaire_kv, :secondaire_kv, :puissance_mva)
            ON CONFLICT (id) DO UPDATE SET
                poste_id = excluded.poste_id, nom = excluded.nom,
                primaire_kv = excluded.primaire_kv, secondaire_kv = excluded.secondaire_kv,
                puissance_mva = excluded.puissance_mva
            """,
            [t.model_dump() for t in reseau.transformateurs],
        )


def initialiser_base(chemin: Path | str, reseau: ConfigReseau) -> None:
    """Crée le schéma si besoin et synchronise le référentiel (opération idempotente)."""
    with connexion_base(chemin) as connexion:
        creer_schema(connexion)
        synchroniser_referentiel(connexion, reseau)
