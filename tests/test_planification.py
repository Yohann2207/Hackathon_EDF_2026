"""Planification assistée des travaux : classement des créneaux, service et API."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from backend.app.db import depot
from backend.app.models.config import Configuration
from backend.app.models.domaine import JourPlanification, Source
from backend.app.services.planification import classer_creneaux, planifier
from backend.app.services.simulation import ErreurSimulation
from tests.outils import MAINTENANT, periode
from tests.test_api import client_connecte

LUNDI = date(2026, 12, 14)  # après « maintenant » (10/12/2026) : situation prévisionnelle


def jour(numero: int, surcout: float, **options) -> JourPlanification:
    """Journée fictive, ``numero`` jours après le 14/12/2026."""
    return JourPlanification(
        jour=LUNDI + timedelta(days=numero),
        evaluable=options.pop("evaluable", True),
        surcout=surcout,
        score_avec_travaux=100 - int(surcout),
        **options,
    )


# --- Classement (fonction pure) ---------------------------------------------------------------


def test_le_creneau_le_moins_risque_passe_en_premier() -> None:
    jours = [jour(0, 25), jour(1, 25), jour(2, 0), jour(3, 0), jour(4, 25)]
    creneaux, pire = classer_creneaux(jours, duree_jours=2, maximum=3)
    assert (creneaux[0].debut, creneaux[0].fin, creneaux[0].surcout_total) == (
        LUNDI + timedelta(days=2),
        LUNDI + timedelta(days=3),
        0,
    )
    assert pire == 50  # les deux créneaux qui touchent les jours à 25


def test_a_surcout_egal_le_plus_precoce_gagne() -> None:
    creneaux, _ = classer_creneaux([jour(k, 4) for k in range(5)], duree_jours=2, maximum=5)
    assert [c.debut for c in creneaux] == [LUNDI + timedelta(days=k) for k in range(4)]


def test_un_jour_sans_donnee_ou_interdit_ecarte_les_creneaux_qui_le_contiennent() -> None:
    jours = [
        jour(0, 0),
        jour(1, 0, evaluable=False),
        jour(2, 0, interdit=True),
        jour(3, 0),
        jour(4, 0),
    ]
    creneaux, _ = classer_creneaux(jours, duree_jours=2, maximum=5)
    assert [c.debut for c in creneaux] == [LUNDI + timedelta(days=3)]


def test_aucun_creneau_possible() -> None:
    assert classer_creneaux([jour(0, 0, interdit=True)], duree_jours=1, maximum=3) == ([], 0.0)


def test_le_creneau_resume_le_pire_jour() -> None:
    jours = [jour(0, 4, risques_n1=1), jour(1, 29, risques_n1=3, postes_hors_tension=1)]
    (creneau,), _ = classer_creneaux(jours, duree_jours=2, maximum=1)
    assert (creneau.surcout_total, creneau.score_pire_jour) == (33, 71)
    assert (creneau.risques_n1_max, creneau.postes_hors_tension_max) == (3, 1)


# --- Service, sur le réseau fictif ------------------------------------------------------------


def programmer_travaux_sur_l03(connexion) -> None:
    """L03 est consignée du 16 au 17/12 : y consigner aussi L02 coupe le poste P04."""
    depot.enregistrer_periodes(
        connexion,
        [
            periode(
                "L03",
                "2026-12-16T00:00",
                "2026-12-18T00:00",
                source=Source.PREVISIONNEL,
            )
        ],
        importe_le=MAINTENANT,
    )


def test_le_creneau_evite_les_travaux_deja_programmes(connexion, configuration) -> None:
    programmer_travaux_sur_l03(connexion)
    plan = planifier(
        connexion, configuration, MAINTENANT, ["L02"], 2, date(2026, 12, 14), date(2026, 12, 20)
    )
    assert plan.creneaux, "au moins un créneau est possible"
    meilleur = plan.creneaux[0]
    chevauche = {date(2026, 12, 16), date(2026, 12, 17)}
    jours_meilleur = {meilleur.debut, meilleur.fin}
    assert not (jours_meilleur & chevauche)
    assert meilleur.surcout_total < plan.pire_surcout
    surcouts = {j.jour: j.surcout for j in plan.jours}
    assert surcouts[date(2026, 12, 16)] > surcouts[date(2026, 12, 14)]


def test_les_parametres_hors_bornes_sont_refuses(connexion, configuration) -> None:
    def plan(**options):
        base = dict(lignes=["L02"], duree_jours=2, debut=date(2026, 12, 14), fin=date(2026, 12, 20))
        base.update(options)
        return planifier(
            connexion,
            configuration,
            MAINTENANT,
            base["lignes"],
            base["duree_jours"],
            base["debut"],
            base["fin"],
        )

    with pytest.raises(ErreurSimulation, match="inconnues"):
        plan(lignes=["L99"])
    with pytest.raises(ErreurSimulation, match="plus courte"):
        plan(duree_jours=10)
    with pytest.raises(ErreurSimulation, match="Durée maximale"):
        plan(duree_jours=configuration.application.planification.duree_max_jours + 1)
    with pytest.raises(ErreurSimulation, match="Fenêtre limitée"):
        plan(fin=date(2026, 12, 14) + timedelta(days=500))


# --- API --------------------------------------------------------------------------------------


@pytest.fixture
def client(configuration: Configuration, monkeypatch: pytest.MonkeyPatch):
    with client_connecte(configuration, monkeypatch) as client:
        yield client


def test_api_planification(client: TestClient) -> None:
    corps = {"lignes": ["L02"], "duree_jours": 2, "debut": "2026-12-14", "fin": "2026-12-20"}
    reponse = client.post("/api/planification", json=corps)
    assert reponse.status_code == 200, reponse.text
    donnees = reponse.json()
    assert len(donnees["jours"]) == 7
    assert 1 <= len(donnees["creneaux"]) <= 5
    assert donnees["creneaux"][0]["surcout_total"] <= donnees["pire_surcout"]


def test_api_ligne_inconnue_ou_corps_invalide(client: TestClient) -> None:
    corps = {"lignes": ["L99"], "duree_jours": 1, "debut": "2026-12-14", "fin": "2026-12-15"}
    assert client.post("/api/planification", json=corps).status_code == 422
    assert client.post("/api/planification", json={**corps, "lignes": []}).status_code == 422
