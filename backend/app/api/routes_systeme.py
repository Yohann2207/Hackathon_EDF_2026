"""Routes « système » : santé, paramètres d'affichage pour le front, journal des imports."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from backend.app import __version__
from backend.app.api.dependances import ConfigurationDep, ConnexionDep, MaintenantDep
from backend.app.api.routes_reseau import reseau
from backend.app.db import depot
from backend.app.models.api import (
    ConfigPublique,
    CopieHorsConnexion,
    ParametresLiaisons,
    PlageDonnees,
    Sante,
)
from backend.app.models.domaine import EntreeJournalImport
from backend.app.services.hors_connexion import construire_copie

routeur = APIRouter(tags=["système"])


@routeur.get("/sante", summary="Vérifier que l'application répond")
def sante(maintenant: MaintenantDep) -> Sante:
    """Réponse minimale, utilisée par la supervision et le contrôle de santé Docker."""
    return Sante(statut="ok", version=__version__, maintenant=maintenant)


@routeur.get("/config", summary="Paramètres d'affichage (états, couches, gravités…)")
def configuration_publique(
    configuration: ConfigurationDep, connexion: ConnexionDep, maintenant: MaintenantDep
) -> ConfigPublique:
    """Tout ce dont le front a besoin pour s'afficher : libellés, couleurs, couches,
    instant « maintenant » et plages de dates couvertes par les données."""
    debut_periodes, fin_periodes = depot.lire_bornes_periodes(connexion)
    debut_transits, fin_transits = depot.lire_bornes_transits(connexion)
    return ConfigPublique(
        nom_application=configuration.application.nom,
        nom_reseau=configuration.reseau.nom,
        maintenant=maintenant,
        etat_par_defaut=configuration.etats.etat_par_defaut,
        etats=configuration.etats.etats,
        couches=configuration.couches.couches,
        types_postes=configuration.reseau.types_postes,
        niveaux_tension=configuration.reseau.niveaux_tension,
        gravites=configuration.contraintes.gravites,
        types_contraintes=configuration.contraintes.types,
        periodes=PlageDonnees(debut=debut_periodes, fin=fin_periodes),
        transits=PlageDonnees(debut=debut_transits, fin=fin_transits),
        couverture_reference=configuration.application.temps.couverture_reference,
        regles_simulation=configuration.contraintes.simulation,
        sante_reseau=configuration.application.sante_reseau,
        planification=configuration.application.planification,
        liaisons=ParametresLiaisons(
            devise=configuration.couts.devise,
            types={nom: t.libelle for nom, t in configuration.couts.types_liaison.items()},
            coefficient_detour=configuration.couts.coefficient_detour,
        ),
    )


@routeur.get("/imports", summary="Derniers imports de fichiers")
def journal_imports(
    connexion: ConnexionDep, limite: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[EntreeJournalImport]:
    """Journal des imports, du plus récent au plus ancien."""
    return depot.lire_journal_imports(connexion, limite)


@routeur.get("/hors-connexion", summary="Préparer les données de consultation hors connexion")
def copie_hors_connexion(
    configuration: ConfigurationDep, connexion: ConnexionDep, maintenant: MaintenantDep
) -> CopieHorsConnexion:
    with connexion:
        connexion.execute("BEGIN")
        return construire_copie(
            connexion,
            configuration,
            configuration_publique(configuration, connexion, maintenant),
            reseau(configuration),
        )
