"""Objets métier échangés entre la base, les services et l'API.

Ces modèles servent aussi de schémas de réponse à l'API : leur documentation
apparaît dans l'OpenAPI générée par FastAPI (page /docs).
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.models.config import (
    MOTIF_IDENTIFIANT,
    Emplacement,
    FondCarte,
    Ligne,
    Poste,
    Saison,
    Transformateur,
)


class ModeleDomaine(BaseModel):
    """Base des objets métier : immuables."""

    model_config = ConfigDict(frozen=True)


class Source(StrEnum):
    """Provenance d'une information d'état."""

    HISTORIQUE = "historique"
    """Base historique : ce qui s'est réellement passé."""
    PREVISIONNEL = "previsionnel"
    """Programme prévisionnel des travaux (fichier d'export importé)."""
    DEFAUT = "defaut"
    """Aucune période connue : état par défaut de la configuration."""
    SIMULATION = "simulation"
    """État imposé par une simulation (consignation ou remise en service virtuelle)."""


SourcePeriode = Literal[Source.HISTORIQUE, Source.PREVISIONNEL]


# =============================================================================
# États des lignes
# =============================================================================


class PeriodeEtat(ModeleDomaine):
    """Période pendant laquelle une ligne est dans un état donné (table ``etats_lignes``).

    L'intervalle est fermé au début et ouvert à la fin : ``[debut, fin[``.
    """

    ligne_id: str
    debut: datetime
    fin: datetime | None = Field(default=None, description="None : période en cours, fin inconnue.")
    etat: str
    annotation: str | None = None
    reference: str | None = Field(default=None, description="Référence du chantier, si connue.")
    source: SourcePeriode

    @model_validator(mode="after")
    def _verifier_bornes(self) -> PeriodeEtat:
        if self.fin is not None and self.fin <= self.debut:
            raise ValueError("la fin de la période doit être postérieure à son début")
        return self

    def contient(self, instant: datetime) -> bool:
        """Indique si l'instant appartient à la période."""
        return self.debut <= instant and (self.fin is None or instant < self.fin)


class EtatLigne(ModeleDomaine):
    """État d'une ligne à un instant donné, avec sa provenance."""

    ligne_id: str
    etat: str
    en_service: bool
    source: Source
    annotation: str | None = None
    reference: str | None = None
    debut: datetime | None = Field(default=None, description="Début de la période retenue.")
    fin: datetime | None = Field(default=None, description="Fin de la période retenue.")


# =============================================================================
# Contraintes
# =============================================================================


class Contrainte(ModeleDomaine):
    """Contrainte (impact) active sur le réseau, affichée dans les popups."""

    id: str = Field(description="Identifiant stable, utilisé pour comparer deux situations.")
    type: str
    gravite: str
    message: str
    origine: Literal["regle", "topologie", "texte", "secours"]
    regle_id: str | None = None
    lignes_declenchantes: list[str] = Field(default_factory=list)
    lignes: list[str] = Field(default_factory=list, description="Lignes concernées.")
    postes: list[str] = Field(default_factory=list, description="Postes concernés.")
    valeur_mw: float | None = None


class ContrainteTexte(ModeleDomaine):
    """Texte de contrainte importé, associé à une ligne (affiché quand elle est hors service)."""

    ligne_id: str
    numero: int
    texte: str


class ConsommationPoste(ModeleDomaine):
    """Consommation de référence d'un poste pour une semaine de l'année (MW)."""

    poste_id: str
    semaine: int = Field(ge=1, le=53)
    valeur_mw: float


class BilanSecours(ModeleDomaine):
    """Possibilité de secours d'un poste privé d'alimentation (ou qui le serait).

    Compare la consommation de référence de la semaine à la puissance que les
    moyens de secours peuvent reprendre pendant la saison.
    """

    poste_id: str
    consommation_mw: float | None
    reprise_mw: float | None
    deficit_mw: float | None = Field(description="Consommation non reprise (0 si couverte).")
    statut: Literal["couvert", "partiel", "aucun", "inconnu"]


class SemaineSecours(ModeleDomaine):
    """Condition d'activation d'une liaison de secours pour une semaine de l'année."""

    semaine: int = Field(ge=1, le=53)
    saison: Saison
    consommation_mw: float | None = Field(description="Consommation de référence de la semaine.")
    reprise_mw: float | None = Field(description="Capacité de reprise de la saison.")
    deficit_mw: float | None = Field(description="Consommation non reprise (0 si couverte).")
    statut: Literal["couvert", "partiel", "aucun", "inconnu"]
    activable: bool = Field(
        description="True si la liaison de secours reprend toute la consommation de la semaine."
    )


class LiaisonSecours(ModeleDomaine):
    """Moyens de secours d'un poste (« sous-lignes ») : réseau de tension inférieure (HTA)
    qui peut reprendre tout ou partie de sa charge si son alimentation HTB est perdue.

    Le classeur EDF fournit, par poste, la capacité de reprise par saison (« reprise N-2
    limite ») et la consommation de chaque semaine ; il ne précise pas depuis quels postes
    voisins le secours est réalimenté.
    """

    id: str = Field(description="Identifiant de la liaison : SEC-<poste>.")
    poste_id: str
    nom_poste: str
    postes_secours: list[str] = Field(
        description="Postes d'où vient le secours (vide si l'origine reste à confirmer)."
    )
    origine: Literal["renseignee", "deduite", "a_confirmer"] = Field(
        description="renseignee : donnée EDF ; deduite : unique voisin HTB du poste ; "
        "a_confirmer : plusieurs voisins possibles (voir candidats)."
    )
    candidats: list[str] = Field(
        description="Voisins HTB du poste, du plus proche au plus éloigné (si à confirmer)."
    )
    reprise_mw: dict[Saison, float]
    semaines: list[SemaineSecours]
    semaines_activables: int = Field(description="Nombre de semaines où le secours suffit.")


class EvaluationSecours(ModeleDomaine):
    """Activation de la liaison de secours d'un poste à un instant donné."""

    instant: datetime
    liaison_id: str
    poste_id: str
    alimente: bool | None = Field(
        description="Le poste est-il encore alimenté par le réseau HTB à cet instant ? "
        "None si l'état du réseau n'est pas connu à cet instant."
    )
    secours_necessaire: bool = Field(description="True si le poste est hors tension.")
    postes_secours: list[str] = Field(description="Postes d'où vient le secours (si connus).")
    postes_secours_alimentes: bool | None = Field(
        description="Les postes de secours sont-ils alimentés à cet instant ? None si inconnu."
    )
    semaine: SemaineSecours


class RisqueN1(ModeleDomaine):
    """Ligne en service dont la perte couperait l'alimentation d'un ou plusieurs postes."""

    ligne_id: str
    postes_coupes: list[str]
    bilans: list[BilanSecours] = Field(default_factory=list)
    deficit_total_mw: float | None = Field(
        default=None, description="Somme des déficits connus des postes coupés."
    )


class ZoneTraversee(ModeleDomaine):
    """Catégorie de zone protégée traversée par une ligne estimée."""

    categorie: str
    libelle: str
    km: float
    multiplicateur: float
    noms: list[str] = Field(description="Zones traversées (noms de la couche IGN).")


class ReliefLigne(ModeleDomaine):
    """Relief le long du tracé d'une ligne estimée (API altimétrique IGN)."""

    denivele_cumule_m: float
    m_par_km: float
    altitude_max_m: float
    classe: str
    multiplicateur: float


class EstimationCout(ModeleDomaine):
    """Estimation indicative du coût d'une ligne ajoutée (paramètres de couts.yaml)."""

    ligne_id: str
    type_liaison: str
    libelle_type: str
    tension_kv: int
    distance_directe_km: float | None = Field(description="À vol d'oiseau.")
    longueur_km: float | None = Field(description="Avec le coefficient de détour.")
    km_mer: float = 0.0
    zones: list[ZoneTraversee] = Field(default_factory=list)
    relief: ReliefLigne | None = None
    cout: float | None = Field(description="Coût estimé, dans la devise de couts.yaml.")
    devise: str
    geographie_connue: bool = Field(
        description="False si les postes n'ont pas de coordonnées GPS : longueur déduite du "
        "schéma, sans mer, zones protégées ni relief."
    )
    alertes: list[str] = Field(default_factory=list)


# =============================================================================
# Système électrique de l'île (open data EDF Corse)
# =============================================================================


class ParFiliere(ModeleDomaine):
    """Puissance d'une filière de production, et sa part du total."""

    filiere: str
    libelle: str
    couleur: str
    couleur_sombre: str | None = None
    mw: float
    part: float = Field(description="Part du total, en %.")


class ProductionElectrique(ModeleDomaine):
    """Production de l'île à un instant, par filière (importations par câble comprises)."""

    source: Literal["temps_reel", "mesure_horaire", "reference"] = Field(
        description="temps_reel / mesure_horaire : mesure de l'instant ; reference : même jour "
        "et même heure de la dernière année publiée (l'instant n'est pas couvert)."
    )
    date_mesure: datetime
    total_mw: float
    filieres: list[ParFiliere]
    part_enr: float | None = Field(description="Part des énergies renouvelables, en %.")
    cout_eur_mwh: float | None = Field(description="Coût moyen de production (€/MWh).")


class SignalEcorsicawatt(ModeleDomaine):
    """Signal eCorsicaWatt : tension du système électrique corse pour l'heure donnée."""

    date: datetime
    texte: str
    couleur: str
    etat_recharge: str | None = None
    taux_recharge_conseille: float | None = None


class BilanAnnuelProduction(ModeleDomaine):
    """Production annuelle de l'île, part renouvelable et émissions de CO2."""

    annee: int
    total_gwh: float
    part_enr: float | None
    co2_kt: float | None


class SystemeElectrique(ModeleDomaine):
    """Réponse de ``GET /api/systeme`` : l'équilibre du système électrique à un instant."""

    instant: datetime
    production: ProductionElectrique | None
    ecorsicawatt: SignalEcorsicawatt | None
    annuel: BilanAnnuelProduction | None
    attribution: str = "EDF SEI-Corse · opendata.edf.fr · Licence Ouverte"


class ProductionCommune(ModeleDomaine):
    """Puissance installée dans une commune (registre des installations de production)."""

    commune: str
    x: float
    y: float
    installations: int
    total_mw: float
    filieres: list[ParFiliere]


class TraceHta(ModeleDomaine):
    """Tronçon du réseau HTA (open data), projeté sur le schéma."""

    nature: Literal["aerien", "souterrain"]
    points: list[tuple[float, float]]


class EtatReseau(ModeleDomaine):
    """Situation complète du réseau à un instant : lignes, contraintes et risques N-1."""

    instant: datetime
    maintenant: datetime
    temporalite: SourcePeriode | None = Field(
        description="Source de la situation. Null si le classeur ne couvre pas cet instant."
    )
    simulation: bool = Field(default=False, description="True si des états ont été simulés.")
    lignes: list[EtatLigne]
    contraintes: list[Contrainte]
    analyse_n1_disponible: bool = True
    risques_n1: list[RisqueN1] = Field(
        default_factory=list,
        description="Lignes critiques : leur perte couperait des postes encore alimentés.",
    )
    secours: list[BilanSecours] = Field(
        default_factory=list, description="Bilan de secours des postes hors tension."
    )
    estimations: list[EstimationCout] = Field(
        default_factory=list, description="Coût estimé des lignes ajoutées par la simulation."
    )


# =============================================================================
# Réalimentation d'un poste
# =============================================================================


class EtapeChemin(ModeleDomaine):
    """Ligne empruntée par un chemin de réalimentation, dans le sens de l'alimentation."""

    ligne_id: str
    depuis: str = Field(description="Poste du côté alimenté.")
    vers: str = Field(description="Poste du côté à réalimenter.")
    a_fermer: bool = Field(description="True si la ligne est hors service : manœuvre nécessaire.")
    etat_actuel: str
    longueur_km: float | None = None
    transit_mw: float | None = Field(
        default=None, description="Transit mesuré (valeur absolue), s'il est connu."
    )
    charge_estimee_mw: float | None = Field(
        default=None,
        description="Transit mesuré (s'il existe) + puissance reprise : charge estimée.",
    )
    capacite_mw: float | None = None
    surcharge: Literal["ok", "surcharge", "inconnue"]


class ContrainteChemin(ModeleDomaine):
    """Contrainte à respecter en appliquant un chemin."""

    contrainte: Contrainte
    nouvelle: bool = Field(description="True si la contrainte n'existe pas avant les manœuvres.")


class PropositionRealimentation(ModeleDomaine):
    """Un chemin de réalimentation et son évaluation."""

    rang: int = Field(description="1 = proposition recommandée.")
    postes: list[str] = Field(description="Postes traversés, de la source au poste visé.")
    source_id: str = Field(description="Poste déjà alimenté d'où part le chemin.")
    etapes: list[EtapeChemin]
    lignes_a_fermer: list[str]
    manoeuvres: int
    longueur_km: float
    postes_realimentes: list[str] = Field(
        description="Tous les postes qui retrouvent l'alimentation grâce aux manœuvres."
    )
    postes_restant_hors_tension: list[str]
    charge_reprise_mw: float | None = Field(
        description="Consommation (connue) des postes réalimentés."
    )
    contraintes: list[ContrainteChemin]
    surcharges: list[str] = Field(description="Lignes du chemin dont la capacité est dépassée.")


class Realimentation(ModeleDomaine):
    """Résultat de la recherche d'un chemin de réalimentation pour un poste."""

    instant: datetime
    poste_id: str
    simulation: bool = Field(description="True si le scénario de simulation a été appliqué.")
    statut: Literal["deja_alimente", "chemin_trouve", "aucun_chemin"]
    propositions: list[PropositionRealimentation] = Field(default_factory=list)


class ChangementLigne(ModeleDomaine):
    """Ligne dont l'état ou l'annotation diffère entre deux instants."""

    ligne_id: str
    avant: EtatLigne
    apres: EtatLigne
    etat_modifie: bool
    annotation_modifiee: bool


class DiffReseau(ModeleDomaine):
    """Différences entre deux situations du réseau."""

    t1: datetime
    t2: datetime
    donnees_disponibles: bool = True
    changements: list[ChangementLigne]
    contraintes_apparues: list[Contrainte]
    contraintes_disparues: list[Contrainte]
    nb_contraintes_maintenues: int
    lignes_ajoutees: list[str] = Field(
        default_factory=list,
        description="Lignes présentes seulement dans la seconde situation (ouvrages simulés).",
    )


class FenetreContrainte(ModeleDomaine):
    """Contrainte et intervalle pendant lequel elle est active."""

    contrainte: Contrainte
    debut: datetime
    fin: datetime


# =============================================================================
# Transits
# =============================================================================


class Transit(ModeleDomaine):
    """Mesure de puissance transitée sur une ligne (MW, positive de poste_a vers poste_b)."""

    ligne_id: str
    horodatage: datetime
    valeur_mw: float


class TransitsReseau(ModeleDomaine):
    """Transits valables à un instant (dernière mesure récente de chaque ligne)."""

    instant: datetime
    transits: list[Transit]


# =============================================================================
# Topologie publiée par l'API
# =============================================================================


class LigneTracee(Ligne):
    """Ligne de la configuration enrichie de son tracé calculé sur le schéma."""

    trace: list[tuple[float, float]] = Field(
        description="Points du tracé schématique. Vide si une extrémité n'est pas positionnée."
    )


class Reseau(ModeleDomaine):
    """Topologie du réseau telle que dessinée par le front."""

    nom: str
    postes: list[Poste]
    lignes: list[LigneTracee]
    transformateurs: list[Transformateur]
    fond_carte: FondCarte | None = None
    emplacements: list[Emplacement] = Field(
        default_factory=list, description="Emplacements où la simulation peut créer un poste."
    )


# =============================================================================
# Ouvrages ajoutés par une simulation
# =============================================================================


class PosteAjoute(ModeleDomaine):
    """Poste créé virtuellement sur un emplacement fixe de reseau.yaml."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=MOTIF_IDENTIFIANT, max_length=40)
    emplacement_id: str = Field(description="Emplacement (village) où le poste est créé.")
    type: str | None = Field(
        default=None, description="Type de poste (par défaut : premier type non source)."
    )
    tension_kv: int | None = Field(
        default=None, gt=0, description="Tension (par défaut : le plus petit niveau déclaré)."
    )
    nom: str | None = Field(
        default=None, min_length=1, max_length=80, description="Nom (par défaut : l'emplacement)."
    )
    consommation_mw: float | None = Field(
        default=None,
        ge=0,
        description="Consommation de référence, la même chaque semaine (bilan de secours).",
    )
    reprise_mw: dict[Saison, Annotated[float, Field(ge=0)]] = Field(
        default_factory=dict,
        description="Capacité de reprise du secours par saison (comme reseau.yaml).",
    )


class LigneAjoutee(ModeleDomaine):
    """Ligne créée virtuellement entre deux postes (existants ou ajoutés)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=MOTIF_IDENTIFIANT, max_length=40)
    poste_a: str
    poste_b: str
    tension_kv: int | None = Field(
        default=None, gt=0, description="Tension (par défaut : le plus petit niveau déclaré)."
    )
    type_liaison: str | None = Field(
        default=None,
        description="Type de liaison de couts.yaml (aerienne, souterraine…) ; défaut : le premier.",
    )


# =============================================================================
# Sous-schéma d'un poste
# =============================================================================


class BarreSchema(ModeleDomaine):
    """Jeu de barres d'un niveau de tension, dessiné horizontalement."""

    tension_kv: int
    y: float
    x_debut: float
    x_fin: float


class DepartSchema(ModeleDomaine):
    """Départ de ligne raccordé à un jeu de barres."""

    ligne_id: str
    nom: str
    vers_poste_id: str
    vers_poste_nom: str
    tension_kv: int
    etat: str
    en_service: bool
    x: float
    y_barre: float
    y_extremite: float


class TransformateurSchema(ModeleDomaine):
    """Transformateur reliant deux jeux de barres."""

    id: str
    nom: str
    puissance_mva: float
    primaire_kv: int
    secondaire_kv: int
    x: float
    y_primaire: float
    y_secondaire: float


class SchemaPoste(ModeleDomaine):
    """Sous-schéma unifilaire simplifié d'un poste, avec une disposition calculée.

    Les coordonnées sont exprimées dans un repère SVG (y vers le bas) de taille
    ``largeur`` x ``hauteur`` : le front et les exports n'ont plus qu'à dessiner.
    """

    poste: Poste
    type_libelle: str
    instant: datetime
    largeur: float
    hauteur: float
    barres: list[BarreSchema]
    departs: list[DepartSchema]
    transformateurs: list[TransformateurSchema]
    contraintes: list[Contrainte]


# =============================================================================
# Imports
# =============================================================================


class RapportImport(ModeleDomaine):
    """Compte rendu d'un import de fichier."""

    type_import: str
    fichier: str
    format: str
    nb_lignes_lues: int
    nb_enregistrements: int
    remplacement: bool = Field(
        description="True si les données précédentes de cette source ont été remplacées."
    )
    avertissements: list[str] = Field(default_factory=list)


class EntreeJournalImport(ModeleDomaine):
    """Ligne du journal des imports."""

    type_import: str
    fichier: str
    format: str
    nb_enregistrements: int
    importe_le: datetime


# =============================================================================
# Vue 3D de la carte
# =============================================================================


class Relief3D(ModeleDomaine):
    """Grille d'altitudes dans le repère du schéma (ligne par ligne, du nord au sud)."""

    x_min: float
    y_min: float
    pas_x: float
    pas_y: float
    nx: int
    ny: int
    altitudes_m: list[int]
    unites_par_metre: float = Field(description="Conversion d'une altitude en unités du schéma.")
    attribution: str
    orthophoto: Orthophoto3D | None = None


class Orthophoto3D(ModeleDomaine):
    """Photographie aérienne à draper sur le relief : adresse et emprise sur le schéma."""

    url: str
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    attribution: str = "IGN BD ORTHO® · Licence Ouverte"


class Poste3D(ModeleDomaine):
    """Poste de la vue 3D : position, rôle et puissance (intensité lumineuse)."""

    id: str
    nom: str
    x: float
    y: float
    source: bool
    alimente: bool
    puissance_mw: float | None = Field(
        description="Source : puissance injectée sur ses lignes ; poste consommateur : "
        "consommation de référence de la semaine (ou, à défaut, transits reçus)."
    )
    simule: bool = Field(default=False, description="Poste ajouté par la simulation affichée.")


class Ligne3D(ModeleDomaine):
    """Ligne de la vue 3D : extrémités, état et transit signé (sens du courant)."""

    id: str
    poste_a: str
    poste_b: str
    en_service: bool
    couleur: str
    transit_mw: float | None = Field(description="Positif de poste_a vers poste_b.")
    simule: bool = Field(default=False, description="Ligne ajoutée par la simulation affichée.")


class Carte3D(ModeleDomaine):
    """Réponse de ``GET /api/carte3d`` : tout ce que la vue 3D affiche à un instant."""

    instant: datetime
    relief: Relief3D | None
    postes: list[Poste3D]
    lignes: list[Ligne3D]
    transits_de_reference: datetime | None = Field(
        default=None,
        description="Si l'instant n'a pas de transit mesuré : instant de référence utilisé "
        "(même jour et même heure de la dernière année mesurée).",
    )
    scenario: str | None = Field(default=None, description="Nom de la simulation affichée.")


class JourPlanification(ModeleDomaine):
    """Évaluation d'une journée de la fenêtre de planification (situation à l'heure d'échantillon).

    ``surcout`` est la pénalité de risque que les travaux ajoutent ce jour-là : situation avec
    les lignes consignées moins situation sans elles (voir ``application.yaml › sante_reseau``).
    """

    jour: date
    evaluable: bool = Field(description="False si aucune donnée d'état ne couvre ce jour.")
    interdit: bool = Field(
        default=False, description="True si la consignation est refusée ce jour-là (source isolée)."
    )
    motif: str | None = Field(
        default=None, description="Raison d'un jour non évaluable ou interdit."
    )
    surcout: float = 0.0
    score_avec_travaux: int | None = None
    risques_n1: int = 0
    postes_hors_tension: int = 0


class CreneauTravaux(ModeleDomaine):
    """Une période possible pour les travaux, avec le risque cumulé qu'elle ajoute."""

    debut: date
    fin: date = Field(description="Dernier jour des travaux (inclus).")
    surcout_total: float = Field(description="Somme des surcoûts de risque sur la durée.")
    score_pire_jour: int = Field(description="Score de santé du jour le plus dégradé (0-100).")
    risques_n1_max: int
    postes_hors_tension_max: int


class PlanTravaux(ModeleDomaine):
    """Résultat de ``POST /api/planification`` : créneaux classés et détail jour par jour."""

    lignes: list[str]
    duree_jours: int
    debut: date
    fin: date
    jours: list[JourPlanification]
    creneaux: list[CreneauTravaux] = Field(
        description="Meilleurs créneaux, le moins risqué d'abord (le premier est recommandé)."
    )
    pire_surcout: float = Field(
        description="Surcoût du créneau le plus risqué parmi ceux possibles (pour l'échelle)."
    )
