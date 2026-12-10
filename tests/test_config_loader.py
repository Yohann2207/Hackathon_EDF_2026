"""Tests du chargement et de la validation de la configuration YAML."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from backend.app.chemins import DOSSIER_CONFIG_DEFAUT
from backend.app.config_loader import (
    VARIABLE_CHEMIN_BASE,
    ErreurConfiguration,
    charger_configuration,
)
from backend.app.models.config import Configuration

Modification = Callable[[dict[str, Any]], Any]


@pytest.fixture
def dossier_config(tmp_path: Path) -> Path:
    """Copie modifiable du dossier config/ du dépôt."""
    return Path(shutil.copytree(DOSSIER_CONFIG_DEFAUT, tmp_path / "config"))


def modifier_yaml(dossier: Path, fichier: str, modification: Modification) -> None:
    """Applique une modification au contenu d'un fichier YAML de la copie."""
    chemin = dossier / fichier
    contenu = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    modification(contenu)
    chemin.write_text(yaml.safe_dump(contenu, allow_unicode=True), encoding="utf-8")


def test_la_configuration_du_depot_est_valide(configuration_depot: Configuration) -> None:
    reseau = configuration_depot.reseau
    assert len(reseau.postes) == 12
    assert len(reseau.lignes) == 16
    assert reseau.ids_sources == {"P02", "P06", "P10", "P11"}
    assert configuration_depot.etats.etat_par_defaut == "sous_tension"


def test_les_chemins_relatifs_sont_resolus(configuration_depot: Configuration) -> None:
    chemin = configuration_depot.application.base_de_donnees.chemin
    assert chemin.is_absolute()
    assert chemin.name == "htb.sqlite"


def test_une_ligne_vers_un_poste_inconnu_est_refusee(dossier_config: Path) -> None:
    modifier_yaml(dossier_config, "reseau.yaml", lambda c: c["lignes"][0].update(poste_b="P99"))
    with pytest.raises(ErreurConfiguration, match=r"reseau\.yaml.*poste inconnu 'P99'"):
        charger_configuration(dossier_config)


def test_une_regle_citant_une_ligne_inconnue_est_refusee(dossier_config: Path) -> None:
    modifier_yaml(
        dossier_config, "contraintes.yaml", lambda c: c["regles"][0]["si"].update(lignes=["L99"])
    )
    with pytest.raises(ErreurConfiguration, match="règle R01 : ligne inconnue 'L99'"):
        charger_configuration(dossier_config)


def test_l_etat_par_defaut_doit_exister(dossier_config: Path) -> None:
    modifier_yaml(dossier_config, "etats.yaml", lambda c: c.update(etat_par_defaut="inexistant"))
    with pytest.raises(ErreurConfiguration, match=r"etats\.yaml.*inexistant"):
        charger_configuration(dossier_config)


def test_une_faute_de_frappe_dans_une_cle_est_signalee(dossier_config: Path) -> None:
    modifier_yaml(dossier_config, "couches.yaml", lambda c: c["couches"][0].update(visibel=True))
    with pytest.raises(ErreurConfiguration, match="visibel"):
        charger_configuration(dossier_config)


def test_un_message_avec_variable_inconnue_est_refuse(dossier_config: Path) -> None:
    def modification(contenu: dict[str, Any]) -> None:
        contenu["regles_topologiques"]["poste_en_antenne"]["message"] = "{poste} en antenne"

    modifier_yaml(dossier_config, "contraintes.yaml", modification)
    with pytest.raises(ErreurConfiguration, match="variables inconnues"):
        charger_configuration(dossier_config)


def test_un_format_d_import_incomplet_est_refuse(dossier_config: Path) -> None:
    def modification(contenu: dict[str, Any]) -> None:
        del contenu["formats"]["travaux_csv"]["colonnes"]["debut"]

    modifier_yaml(dossier_config, "imports.yaml", modification)
    with pytest.raises(ErreurConfiguration, match="colonnes obligatoires non décrites"):
        charger_configuration(dossier_config)


def test_un_fichier_manquant_est_signale(dossier_config: Path) -> None:
    (dossier_config / "etats.yaml").unlink()
    with pytest.raises(ErreurConfiguration, match="introuvable"):
        charger_configuration(dossier_config)


def test_une_variable_d_environnement_surcharge_la_base(
    dossier_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(VARIABLE_CHEMIN_BASE, str(tmp_path / "autre.sqlite"))
    configuration = charger_configuration(dossier_config)
    assert configuration.application.base_de_donnees.chemin == tmp_path / "autre.sqlite"
