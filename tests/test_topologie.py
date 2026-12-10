"""Tests de l'analyse de graphe (ponts, postes alimentés, postes sécurisés N-1)."""

from __future__ import annotations

from backend.app.services.topologie import (
    Arete,
    construire_adjacence,
    postes_alimentes,
    postes_securises,
    trouver_ponts,
)


def aretes(*couples: str) -> list[Arete]:
    """``aretes("AB", "BC")`` → lignes A-B et B-C, numérotées dans l'ordre."""
    return [Arete(f"L{rang}", couple[0], couple[1]) for rang, couple in enumerate(couples, start=1)]


def test_dans_une_chaine_toutes_les_lignes_sont_des_ponts() -> None:
    graphe = construire_adjacence("ABC", aretes("AB", "BC"))
    assert trouver_ponts(graphe) == {"L1", "L2"}


def test_une_boucle_n_a_aucun_pont() -> None:
    graphe = construire_adjacence("ABC", aretes("AB", "BC", "CA"))
    assert trouver_ponts(graphe) == set()


def test_deux_lignes_paralleles_ne_sont_pas_des_ponts() -> None:
    graphe = construire_adjacence("ABC", aretes("AB", "AB", "BC"))
    assert trouver_ponts(graphe) == {"L3"}


def test_postes_alimentes_depuis_les_sources() -> None:
    assert postes_alimentes("ABCD", aretes("AB", "CD"), sources=["A"]) == {"A", "B"}


def test_une_boucle_avec_une_source_est_securisee() -> None:
    assert postes_securises("SABC", aretes("SA", "AB", "BC", "CS"), sources=["S"]) == set("SABC")


def test_une_antenne_n_est_pas_securisee() -> None:
    assert postes_securises("SAB", aretes("SA", "AB"), sources=["S"]) == {"S"}


def test_un_poste_entre_deux_sources_est_securise() -> None:
    # S - X - T avec deux sources S et T : la perte d'une ligne laisse X alimenté par l'autre.
    assert postes_securises("SXT", aretes("SX", "XT"), sources=["S", "T"]) == {"S", "X", "T"}


def test_une_boucle_avec_une_antenne_seule_l_antenne_est_fragile() -> None:
    securises = postes_securises("SABT", aretes("SA", "AB", "BS", "BT"), sources=["S"])
    assert securises == {"S", "A", "B"}
