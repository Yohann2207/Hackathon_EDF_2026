"""Tests du calcul des contraintes (règles métier et analyse de topologie)."""

from __future__ import annotations

from backend.app.models.config import Configuration
from backend.app.services.contraintes import evaluer_contraintes
from tests.outils import etats_lignes


def ids_contraintes(configuration: Configuration, **etats: str) -> list[str]:
    """Identifiants des contraintes actives quand les lignes citées sont dans l'état donné."""
    return [c.id for c in evaluer_contraintes(etats_lignes(configuration, **etats), configuration)]


def test_aucune_contrainte_en_situation_normale(configuration: Configuration) -> None:
    assert ids_contraintes(configuration) == []


def test_ouvrir_une_ligne_de_boucle_met_un_poste_en_antenne(configuration: Configuration) -> None:
    # L02 (LEVANTE - SIROCCO) ouverte : SIROCCO ne tient plus que par L03.
    assert sorted(ids_contraintes(configuration, L02="consignee")) == ["R01-1", "TOPO-ANT-P04"]


def test_ouvrir_les_deux_lignes_d_un_poste_le_coupe(configuration: Configuration) -> None:
    etats = etats_lignes(configuration, L02="consignee", L03="consignee")
    contraintes = evaluer_contraintes(etats, configuration)
    hors_tension = next(c for c in contraintes if c.id == "TOPO-HT-P04")
    assert hors_tension.gravite == "critique"
    assert hors_tension.message.startswith("SIROCCO (P04) est hors tension")
    assert "TOPO-ANT-P04" not in {c.id for c in contraintes}


def test_une_antenne_structurelle_ouverte_est_hors_tension(configuration: Configuration) -> None:
    # TRAMONTANE n'est relié que par L11 : jamais « en antenne » au sens N-1,
    # mais hors tension dès que L11 est ouverte.
    assert sorted(ids_contraintes(configuration, L11="consignee")) == ["R08-1", "TOPO-HT-P01"]


def test_une_regle_a_plusieurs_lignes_exige_toutes_les_lignes(configuration: Configuration) -> None:
    assert "R06-1" not in ids_contraintes(configuration, L05="consignee")
    assert "R06-1" in ids_contraintes(configuration, L05="consignee", L15="consignee")


def test_une_ligne_en_etat_special_reste_en_service(configuration: Configuration) -> None:
    # Seule la règle R07 se déclenche : aucune conséquence topologique.
    assert ids_contraintes(configuration, L09="special") == ["R07-1"]


def test_les_contraintes_sont_triees_par_gravite(configuration: Configuration) -> None:
    etats = etats_lignes(configuration, L08="consignee", L12="consignee")
    contraintes = evaluer_contraintes(etats, configuration)
    rangs = [configuration.contraintes.rang(c.gravite) for c in contraintes]
    assert rangs == sorted(rangs, reverse=True)
    assert contraintes[0].id == "R04-1"


def test_une_regle_topologique_desactivee_ne_produit_rien(configuration: Configuration) -> None:
    regles = configuration.contraintes.regles_topologiques
    desactivee = regles.poste_en_antenne.model_copy(update={"actif": False})
    contraintes = configuration.contraintes.model_copy(
        update={"regles_topologiques": regles.model_copy(update={"poste_en_antenne": desactivee})}
    )
    configuration = configuration.model_copy(update={"contraintes": contraintes})
    assert ids_contraintes(configuration, L02="consignee") == ["R01-1"]
