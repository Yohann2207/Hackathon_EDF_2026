"""Tests du sous-schéma des postes et du tracé des lignes."""

from __future__ import annotations

import math

import pytest

from backend.app.models.config import Configuration, Ligne
from backend.app.models.domaine import EtatReseau, SchemaPoste, Source
from backend.app.services.contraintes import evaluer_contraintes
from backend.app.services.geometrie import milieu, tracer_lignes
from backend.app.services.schema_poste import PosteInconnu, construire_schema_poste
from tests.outils import MAINTENANT, etats_lignes


def schema(configuration: Configuration, poste_id: str, **etats: str) -> SchemaPoste:
    """Sous-schéma d'un poste quand les lignes citées sont dans l'état donné."""
    lignes = etats_lignes(configuration, **etats)
    etat = EtatReseau(
        instant=MAINTENANT,
        maintenant=MAINTENANT,
        temporalite=Source.HISTORIQUE,
        lignes=lignes,
        contraintes=evaluer_contraintes(lignes, configuration),
    )
    return construire_schema_poste(poste_id, configuration, etat)


def test_schema_d_un_poste_a_trois_niveaux_de_tension(configuration: Configuration) -> None:
    gregale = schema(configuration, "P02", L11="consignee")

    assert [b.tension_kv for b in gregale.barres] == [150, 90, 20]
    assert sorted(d.ligne_id for d in gregale.departs) == ["L01", "L07", "L08", "L11"]
    assert len(gregale.transformateurs) == 2
    l11 = next(d for d in gregale.departs if d.ligne_id == "L11")
    assert (l11.etat, l11.en_service, l11.vers_poste_nom) == ("consignee", False, "TRAMONTANE")


def test_les_elements_du_schema_restent_dans_le_cadre(configuration: Configuration) -> None:
    bora = schema(configuration, "P09")
    for depart in bora.departs:
        assert 0 < depart.x < bora.largeur
        assert 0 < depart.y_extremite < depart.y_barre < bora.hauteur
    barres = {b.tension_kv: b.y for b in bora.barres}
    for transformateur in bora.transformateurs:
        assert transformateur.y_primaire == barres[transformateur.primaire_kv]


def test_le_schema_reprend_les_contraintes_du_poste(configuration: Configuration) -> None:
    sirocco = schema(configuration, "P04", L02="consignee")
    # TOPO-ANT-P04 cite le poste ; R01-1 limite L03, qui y est raccordée.
    assert {c.id for c in sirocco.contraintes} == {"R01-1", "TOPO-ANT-P04"}


def test_un_poste_inconnu_leve_une_erreur(configuration: Configuration) -> None:
    with pytest.raises(PosteInconnu):
        schema(configuration, "P99")


def test_une_ligne_simple_relie_les_centres_des_postes(configuration: Configuration) -> None:
    postes = configuration.reseau.postes_par_id
    gregale, levante = postes["P02"], postes["P03"]
    trace = tracer_lignes(configuration.reseau)["L01"]
    assert trace == [(gregale.x, gregale.y), (levante.x, levante.y)]


def test_deux_lignes_paralleles_sont_ecartees(configuration: Configuration) -> None:
    doublon = Ligne(
        id="L01bis", nom="LEVANTE - GREGALE", poste_a="P03", poste_b="P02", tension_kv=90
    )
    reseau = configuration.reseau.model_copy(
        update={"lignes": [*configuration.reseau.lignes, doublon]}
    )
    traces = tracer_lignes(reseau)

    # Extrémités au centre des postes ; points intermédiaires de part et d'autre.
    assert traces["L01"][0] == traces["L01bis"][-1]
    ecart = math.dist(traces["L01"][1], traces["L01bis"][2])
    assert ecart == pytest.approx(reseau.ecart_lignes_paralleles)


def test_milieu_d_un_trace_coude() -> None:
    assert milieu([(0, 0), (10, 0), (10, 10)]) == (10, 0)
