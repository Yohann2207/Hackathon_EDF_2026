"""Modèles propres à l'API : corps de requêtes et réponses qui ne sont pas des objets métier."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.models.config import (
    Couche,
    CouvertureReference,
    DefinitionEtat,
    Gravite,
    NiveauTension,
    ReglesSimulation,
    TypeContrainte,
    TypePoste,
)
from backend.app.models.domaine import (
    ConsommationPoste,
    EtatReseau,
    LigneAjoutee,
    ModeleDomaine,
    PeriodeEtat,
    PosteAjoute,
    Reseau,
    SchemaPoste,
)

#: Nombre maximal de lignes citées dans une simulation (garde-fou).
MAX_LIGNES_SIMULEES = 200
#: Nombre maximal de postes ajoutés dans une simulation (garde-fou).
MAX_POSTES_AJOUTES = 100


class Sante(ModeleDomaine):
    """Réponse de ``GET /api/sante``."""

    statut: Literal["ok"]
    version: str
    maintenant: datetime


class PlageDonnees(ModeleDomaine):
    """Première et dernière date disponibles pour un type de données."""

    debut: datetime | None
    fin: datetime | None


class ConfigPublique(ModeleDomaine):
    """Paramètres d'affichage transmis au front, issus des fichiers YAML.

    Le front n'a aucune couleur, aucun libellé ni aucune couche codés en dur :
    tout vient de cette réponse.
    """

    nom_application: str
    nom_reseau: str
    maintenant: datetime
    etat_par_defaut: str
    etats: dict[str, DefinitionEtat]
    couches: list[Couche]
    types_postes: dict[str, TypePoste]
    niveaux_tension: dict[int, NiveauTension]
    gravites: dict[str, Gravite]
    types_contraintes: dict[str, TypeContrainte]
    periodes: PlageDonnees
    transits: PlageDonnees
    couverture_reference: CouvertureReference | None = None
    regles_simulation: ReglesSimulation = Field(default_factory=ReglesSimulation)


class EvenementVisualisation(PeriodeEtat):
    """Événement classé selon le motif connu dans sa source."""

    categorie: Literal["consignation", "indisponibilite", "etat_special"]


class PlageHorsService(ModeleDomaine):
    """Intervalle `[debut, fin[` où une ligne est déclarée hors service."""

    ligne_id: str
    debut: datetime
    fin: datetime


class DonneesVisualisation(ModeleDomaine):
    """Mesures de référence et événements du tableau de bord."""

    consommations: list[ConsommationPoste]
    evenements: list[EvenementVisualisation]
    plages_hors_service: list[PlageHorsService]


class SerieTransitsLocale(ModeleDomaine):
    """Mesures ordonnées par date civile, stockées en colonnes compactes."""

    secondes: list[int]
    puissances_mw: list[float]


class CopieHorsConnexion(ModeleDomaine):
    """Données de consultation préparées par le serveur pour un navigateur."""

    version: Literal[1] = 1
    generee_le: datetime
    debut: datetime
    fin: datetime
    config: ConfigPublique
    reseau: Reseau
    situations: list[EtatReseau]
    evenements: list[PeriodeEtat]
    visualisation: DonneesVisualisation
    schemas: dict[str, SchemaPoste]
    transits: dict[str, SerieTransitsLocale]
    validite_transits_secondes: int


class RequeteSimulation(BaseModel):
    """Corps de ``POST /api/simulation``."""

    model_config = ConfigDict(extra="forbid")

    instant: datetime | None = Field(
        default=None, description="Situation de départ (par défaut : maintenant)."
    )
    lignes_hors_service: list[str] = Field(
        default_factory=list,
        max_length=MAX_LIGNES_SIMULEES,
        description="Lignes à mettre virtuellement hors service.",
    )
    lignes_en_service: list[str] = Field(
        default_factory=list,
        max_length=MAX_LIGNES_SIMULEES,
        description="Lignes à remettre virtuellement en service (ex. : chantier annulé).",
    )
    postes_ajoutes: list[PosteAjoute] = Field(
        default_factory=list,
        max_length=MAX_POSTES_AJOUTES,
        description="Postes créés virtuellement sur des emplacements fixes.",
    )
    lignes_ajoutees: list[LigneAjoutee] = Field(
        default_factory=list,
        max_length=MAX_LIGNES_SIMULEES,
        description="Lignes créées virtuellement entre deux postes.",
    )


class RequeteRealimentation(RequeteSimulation):
    """Corps de ``POST /api/realimentation`` : scénario de simulation et poste à réalimenter."""

    poste_id: str = Field(description="Poste privé d'alimentation à réalimenter.")


class ErreurDetaillee(ModeleDomaine):
    """Réponse d'erreur avec détails (ex. : import refusé)."""

    detail: str
    erreurs: list[str] = Field(default_factory=list)
