"""Modèles propres à l'API : corps de requêtes et réponses qui ne sont pas des objets métier."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.models.config import (
    Couche,
    CouvertureReference,
    DefinitionEtat,
    Gravite,
    NiveauTension,
    ParametresPlanification,
    ParametresSanteReseau,
    ReglesSimulation,
    StyleHta,
    TypeContrainte,
    TypePoste,
)
from backend.app.models.domaine import (
    ConsommationPoste,
    DiffReseau,
    EtatReseau,
    LigneAjoutee,
    ModeleDomaine,
    PeriodeEtat,
    PosteAjoute,
    Reseau,
    SchemaPoste,
    TraceHta,
)

#: Nombre maximal de lignes citées dans une simulation (garde-fou).
MAX_LIGNES_SIMULEES = 200
#: Nombre maximal de catastrophes dans un scénario (garde-fou).
MAX_CATASTROPHES = 20
#: Longueur maximale du nom d'un scénario sauvegardé.
LONGUEUR_MAX_NOM_SCENARIO = 80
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
    liaisons: ParametresLiaisons = Field(
        description="Types de liaison proposés à la création d'une ligne (couts.yaml)."
    )
    planification: ParametresPlanification = Field(
        default_factory=ParametresPlanification,
        description="Bornes de la planification assistée des travaux (application.yaml).",
    )
    sante_reseau: ParametresSanteReseau = Field(
        default_factory=ParametresSanteReseau,
        description="Pénalités et seuils de la jauge de santé du réseau (application.yaml).",
    )


class ReseauHta(ModeleDomaine):
    """Réponse de ``GET /api/opendata/reseau-hta`` : tronçons projetés et leur style."""

    styles: dict[str, StyleHta]
    traces: list[TraceHta]


class ParametresLiaisons(ModeleDomaine):
    """Ce dont le front a besoin pour proposer un type de liaison et afficher les coûts."""

    devise: str
    types: dict[str, str] = Field(description="Identifiant → libellé, le premier par défaut.")
    coefficient_detour: float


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


class CatastropheSimulee(BaseModel):
    """Catastrophe naturelle posée sur la carte, avec les ouvrages qu'elle met hors service.

    La zone (``x``, ``y``, ``rayon_km``) sert à l'affichage et à la sauvegarde ; l'effet sur le
    réseau vient de ``lignes``, calculées par le client d'après les règles du type.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=40)
    type: str = Field(min_length=1, max_length=60)
    x: float
    y: float
    rayon_km: float = Field(gt=0)
    postes: list[str] = Field(default_factory=list, max_length=MAX_LIGNES_SIMULEES)
    lignes: list[str] = Field(default_factory=list, max_length=MAX_LIGNES_SIMULEES)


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


class ContenuScenario(BaseModel):
    """Actions d'un scénario de simulation, sans l'instant auquel il s'applique."""

    model_config = ConfigDict(extra="forbid")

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
    catastrophes: list[CatastropheSimulee] = Field(
        default_factory=list,
        max_length=MAX_CATASTROPHES,
        description="Catastrophes naturelles simulées : les lignes qu'elles touchent sont hors "
        "service ; contrairement à une coupure volontaire, elles peuvent isoler une source.",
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

    @property
    def lignes_sinistrees(self) -> list[str]:
        """Lignes mises hors service par les catastrophes (sans doublon, ordre stable)."""
        return sorted({ligne for c in self.catastrophes for ligne in c.lignes})


class RequeteSimulation(ContenuScenario):
    """Corps de ``POST /api/simulation`` : un scénario et l'instant de départ."""

    instant: datetime | None = Field(
        default=None, description="Situation de départ (par défaut : maintenant)."
    )


class RequeteScenario(BaseModel):
    """Corps de ``POST /api/scenarios`` : sauvegarde d'une simulation."""

    model_config = ConfigDict(extra="forbid")

    nom: str = Field(min_length=1, max_length=LONGUEUR_MAX_NOM_SCENARIO)
    instant: datetime = Field(description="Instant auquel le scénario s'applique.")
    scenario: ContenuScenario


class ComparaisonScenario(ModeleDomaine):
    """Réponse de ``GET /api/scenarios/{id}/comparaison`` : situation réelle vs simulée."""

    scenario: ScenarioSauvegarde
    etat: EtatReseau = Field(description="Situation simulée, à l'instant du scénario.")
    diff: DiffReseau = Field(description="Situation réelle à t → situation simulée.")


class ScenarioSauvegarde(ModeleDomaine):
    """Scénario de simulation enregistré en base."""

    id: int
    nom: str
    instant: datetime
    cree_le: datetime
    scenario: ContenuScenario


class RequeteRealimentation(RequeteSimulation):
    """Corps de ``POST /api/realimentation`` : scénario de simulation et poste à réalimenter."""

    poste_id: str = Field(description="Poste privé d'alimentation à réalimenter.")


class ErreurDetaillee(ModeleDomaine):
    """Réponse d'erreur avec détails (ex. : import refusé)."""

    detail: str
    erreurs: list[str] = Field(default_factory=list)


class RequetePlanification(BaseModel):
    """Corps de ``POST /api/planification`` : travaux à placer dans une fenêtre de dates."""

    model_config = ConfigDict(extra="forbid")

    lignes: list[str] = Field(
        min_length=1, max_length=50, description="Lignes consignées pendant les travaux."
    )
    duree_jours: int = Field(ge=1, le=366, description="Durée des travaux, en jours.")
    debut: date = Field(description="Premier jour de la fenêtre de recherche.")
    fin: date = Field(description="Dernier jour de la fenêtre : les travaux doivent y tenir.")
