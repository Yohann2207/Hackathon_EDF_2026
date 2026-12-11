"""Modèles Pydantic des fichiers de configuration YAML (dossier ``config/``).

Un modèle par fichier : :class:`ConfigApplication`, :class:`ConfigReseau`,
:class:`ConfigEtats`, :class:`ConfigCouches`, :class:`ConfigContraintes` et
:class:`ConfigImports`. Chaque modèle vérifie sa propre cohérence ;
:class:`Configuration` les regroupe et vérifie les références entre fichiers
(par exemple une règle de contrainte qui cite une ligne inexistante).

Les modèles refusent les clés inconnues (``extra="forbid"``) : une faute de frappe
dans un fichier YAML est signalée au démarrage au lieu d'être ignorée en silence.
"""

from __future__ import annotations

import codecs
import string
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, time
from functools import cached_property
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    ValidationInfo,
    field_validator,
    model_validator,
)

#: Format des identifiants (postes, lignes, règles, couches…).
MOTIF_IDENTIFIANT = r"^[A-Za-z0-9_.-]+$"
#: Couleur hexadécimale « #rrggbb ».
MOTIF_COULEUR = r"^#[0-9a-fA-F]{6}$"
#: Motif de tirets SVG (stroke-dasharray) : nombres séparés par des espaces, ex. « 9 6 ».
MOTIF_POINTILLES = r"^\d+(\.\d+)?( \d+(\.\d+)?)*$"


class ModeleConfig(BaseModel):
    """Base des modèles de configuration : immuables, clés inconnues refusées."""

    model_config = ConfigDict(extra="forbid", frozen=True)


def _doublons(identifiants: Iterable[str]) -> list[str]:
    """Renvoie, triés, les identifiants présents plusieurs fois."""
    return sorted(identifiant for identifiant, nb in Counter(identifiants).items() if nb > 1)


def _resoudre_depuis_racine(chemin: Path, info: ValidationInfo) -> Path:
    """Rend absolu un chemin relatif, à partir de la racine fournie en contexte de validation."""
    racine = (info.context or {}).get("racine")
    if chemin.is_absolute() or racine is None:
        return chemin
    return (Path(racine) / chemin).resolve()


# =============================================================================
# application.yaml
# =============================================================================


class ParametresBase(ModeleConfig):
    """Emplacement du fichier SQLite."""

    chemin: Path

    @field_validator("chemin")
    @classmethod
    def _resoudre(cls, chemin: Path, info: ValidationInfo) -> Path:
        return _resoudre_depuis_racine(chemin, info)


class PlageReference(ModeleConfig):
    """Intervalle couvert par les relevés horaires, fin exclue."""

    debut: datetime
    fin: datetime

    @model_validator(mode="after")
    def _verifier_bornes(self) -> PlageReference:
        if self.debut.tzinfo is not None or self.fin.tzinfo is not None or self.debut >= self.fin:
            raise ValueError("indiquer une plage croissante en heure locale, sans fuseau")
        return self


CouvertureReference = dict[Literal["historique", "previsionnel"], list[PlageReference]]


class ParametresTemps(ModeleConfig):
    """Fuseau horaire et horloge de l'application."""

    fuseau_horaire: str = "Europe/Paris"
    maintenant_fige: datetime | None = None
    couverture_reference: CouvertureReference | None = None

    @field_validator("fuseau_horaire")
    @classmethod
    def _verifier_fuseau(cls, fuseau: str) -> str:
        try:
            ZoneInfo(fuseau)
        except (ZoneInfoNotFoundError, ValueError) as erreur:
            raise ValueError(f"fuseau horaire inconnu : {fuseau!r}") from erreur
        return fuseau

    @field_validator("maintenant_fige")
    @classmethod
    def _heure_locale(cls, instant: datetime | None) -> datetime | None:
        if instant is not None and instant.tzinfo is not None:
            raise ValueError("indiquer une heure locale sans fuseau, ex. 2026-12-11T10:00")
        return instant


class ParametresTransits(ModeleConfig):
    """Lecture des transits."""

    validite_minutes: int = Field(default=90, gt=0)


class ParametresApi(ModeleConfig):
    """Paramètres HTTP de l'API."""

    origines_cors: list[str] = Field(default_factory=list)
    scenarios_max: int = Field(
        default=100, gt=0, description="Nombre maximal de simulations sauvegardées en base."
    )


class ParametresTeleversement(ModeleConfig):
    """Envoi de fichiers via l'API (import du programme de travaux)."""

    taille_max_ko: int = Field(default=2048, gt=0)
    extensions_autorisees: list[str] = Field(default_factory=lambda: [".csv"])
    variable_jeton: str = "HTB_JETON_IMPORT"


class ParametresExports(ModeleConfig):
    """Rendu des exports graphiques et du rapport Word."""

    dpi_png: int = Field(default=150, ge=50, le=600)
    largeur_pouces: float = Field(default=9.0, gt=0, le=40)
    heure_rapport: time = time(12, 0)


class ParametresRealimentation(ModeleConfig):
    """Recherche automatique d'un chemin de réalimentation."""

    propositions_max: int = Field(default=3, ge=1, le=10)
    longueur_defaut_km: float = Field(
        default=10.0,
        gt=0,
        description="Longueur supposée d'une ligne dont la longueur est inconnue (départage "
        "les chemins qui demandent autant de manœuvres).",
    )


class ParametresPlanification(ModeleConfig):
    """Planification assistée des travaux : recherche du créneau le moins risqué."""

    horizon_max_jours: int = Field(
        default=90, ge=1, le=366, description="Largeur maximale de la fenêtre de recherche."
    )
    duree_max_jours: int = Field(
        default=30, ge=1, le=120, description="Durée maximale des travaux."
    )
    heure_echantillon: time = Field(
        default=time(12, 0),
        description="Heure à laquelle la situation de chaque journée est évaluée.",
    )
    creneaux_max: int = Field(default=5, ge=1, le=20, description="Créneaux proposés au plus.")
    lignes_max: int = Field(default=5, ge=1, le=20, description="Lignes consignées au plus.")


class ParametresSanteReseau(ModeleConfig):
    """Jauge de santé du réseau (onglet Visualisation) : score de 0 à 100.

    Le score part de 100 et perd, pour chaque anomalie de la situation affichée, le nombre de
    points indiqué ici. Les seuils fixent la couleur de la jauge (bon / vigilance / critique).
    """

    penalite_poste_hors_tension: float = Field(default=25.0, ge=0)
    penalite_risque_n1: float = Field(default=4.0, ge=0)
    penalite_secours_insuffisant: float = Field(default=5.0, ge=0)
    penalite_ligne_indisponible: float = Field(default=1.5, ge=0)
    seuil_bon: int = Field(default=80, ge=0, le=100)
    seuil_vigilance: int = Field(default=50, ge=0, le=100)

    @model_validator(mode="after")
    def _seuils_ordonnes(self) -> ParametresSanteReseau:
        if self.seuil_vigilance > self.seuil_bon:
            raise ValueError("seuil_vigilance doit être inférieur ou égal à seuil_bon.")
        return self


class ParametresFront(ModeleConfig):
    """Front compilé servi par le backend."""

    dossier_dist: Path

    @field_validator("dossier_dist")
    @classmethod
    def _resoudre(cls, chemin: Path, info: ValidationInfo) -> Path:
        return _resoudre_depuis_racine(chemin, info)


class ConfigApplication(ModeleConfig):
    """Contenu de ``application.yaml`` : paramètres techniques."""

    nom: str
    base_de_donnees: ParametresBase
    front: ParametresFront
    temps: ParametresTemps = Field(default_factory=ParametresTemps)
    transits: ParametresTransits = Field(default_factory=ParametresTransits)
    api: ParametresApi = Field(default_factory=ParametresApi)
    televersement: ParametresTeleversement = Field(default_factory=ParametresTeleversement)
    exports: ParametresExports = Field(default_factory=ParametresExports)
    realimentation: ParametresRealimentation = Field(default_factory=ParametresRealimentation)
    sante_reseau: ParametresSanteReseau = Field(default_factory=ParametresSanteReseau)
    planification: ParametresPlanification = Field(default_factory=ParametresPlanification)


# =============================================================================
# reseau.yaml
# =============================================================================

Symbole = Literal["cercle", "carre", "losange", "triangle"]
PositionEtiquette = Literal["droite", "gauche", "haut", "bas"]
Saison = Literal["hiver", "ete"]


class TypePoste(ModeleConfig):
    """Type de poste : libellé, symbole sur le schéma et rôle de source d'énergie."""

    libelle: str
    symbole: Symbole = "cercle"
    est_source: bool = False


class NiveauTension(ModeleConfig):
    """Niveau de tension : libellé et épaisseur du trait (pixels)."""

    libelle: str
    epaisseur: float = Field(gt=0)
    capacite_mw: float | None = Field(
        default=None,
        gt=0,
        description="Capacité de transit par défaut des lignes de ce niveau (recherche de "
        "réalimentation : détection des surcharges). Absente : surcharge non évaluée.",
    )


class Poste(ModeleConfig):
    """Poste électrique, positionné sur le schéma (x vers la droite, y vers le bas)."""

    id: str = Field(pattern=MOTIF_IDENTIFIANT)
    nom: str = Field(min_length=1)
    type: str
    tension_kv: int = Field(gt=0)
    x: float | None = None
    y: float | None = None
    etiquette: PositionEtiquette = "droite"
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    reprise_mw: dict[Saison, float] = Field(
        default_factory=dict,
        description="Puissance que le secours peut reprendre si le poste perd son alimentation.",
    )
    secours_depuis: list[str] = Field(
        default_factory=list,
        description="Postes qui réalimentent ce poste par le réseau HTA (liaisons de secours). "
        "Vide : déduit de la topologie quand le poste n'a qu'un voisin HTB.",
    )

    @model_validator(mode="after")
    def _verifier_position(self) -> Poste:
        if (self.x is None) != (self.y is None):
            raise ValueError("renseigner x et y ensemble")
        return self


class Ligne(ModeleConfig):
    """Ligne HTB entre deux postes. Le sens poste_a → poste_b est le sens positif des transits."""

    id: str = Field(pattern=MOTIF_IDENTIFIANT)
    nom: str = Field(min_length=1)
    poste_a: str
    poste_b: str
    tension_kv: int = Field(gt=0)
    longueur_km: float | None = Field(default=None, gt=0)
    capacite_mw: float | None = Field(
        default=None,
        gt=0,
        description="Capacité de transit de la ligne ; à défaut, celle de son niveau de tension.",
    )
    via: list[tuple[float, float]] = Field(default_factory=list)

    @model_validator(mode="after")
    def _extremites_distinctes(self) -> Ligne:
        if self.poste_a == self.poste_b:
            raise ValueError(f"la ligne {self.id} relie le poste {self.poste_a} à lui-même")
        return self


class Transformateur(ModeleConfig):
    """Transformateur installé dans un poste."""

    id: str = Field(pattern=MOTIF_IDENTIFIANT)
    poste_id: str
    nom: str
    primaire_kv: int = Field(gt=0)
    secondaire_kv: int = Field(gt=0)
    puissance_mva: float = Field(gt=0)


class Emplacement(ModeleConfig):
    """Emplacement fixe (village candidat) où la simulation peut créer un nouveau poste."""

    id: str = Field(pattern=MOTIF_IDENTIFIANT)
    nom: str = Field(min_length=1)
    x: float
    y: float
    population: int | None = Field(default=None, ge=0, description="Pour trier la recherche.")
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    consommation_mwh_an: float | None = Field(
        default=None, ge=0, description="Consommation annuelle de la commune (open data EDF)."
    )
    annee_consommation: int | None = None


class ProjectionCarte(ModeleConfig):
    """Projection équirectangulaire locale (GPS → repère du schéma), mémorisée à l'import."""

    longitude_min: float
    latitude_max: float
    echelle: float = Field(gt=0)
    correction: float = Field(gt=0)
    marge: float

    def projeter(self, longitude: float, latitude: float) -> tuple[float, float]:
        """Position sur le schéma d'un point GPS (même calcul que l'import)."""
        x = self.marge + (longitude - self.longitude_min) * self.correction * self.echelle
        y = self.marge + (self.latitude_max - latitude) * self.echelle
        return round(x, 1), round(y, 1)


class FondCarte(ModeleConfig):
    """Polygones (anneaux) projetés dans le même repère que les postes."""

    attribution: str
    source: HttpUrl
    polygones: list[list[list[tuple[float, float]]]] = Field(min_length=1)


class ConfigReseau(ModeleConfig):
    """Contenu de ``reseau.yaml`` : topologie du réseau et catalogues associés."""

    nom: str
    types_postes: dict[str, TypePoste] = Field(min_length=1)
    niveaux_tension: dict[int, NiveauTension] = Field(min_length=1)
    ecart_lignes_paralleles: float = Field(default=14.0, gt=0)
    fond_carte: FondCarte | None = None
    projection: ProjectionCarte | None = Field(
        default=None, description="Projection GPS → schéma (réseau importé avec des GPS)."
    )
    postes: list[Poste] = Field(min_length=1)
    lignes: list[Ligne]
    transformateurs: list[Transformateur] = Field(default_factory=list)
    emplacements: list[Emplacement] = Field(
        default_factory=list,
        description="Emplacements fixes proposés pour ajouter un poste en simulation.",
    )

    @model_validator(mode="after")
    def _verifier_coherence(self) -> ConfigReseau:
        erreurs: list[str] = []
        for famille, identifiants in (
            ("postes", [p.id for p in self.postes]),
            ("lignes", [ligne.id for ligne in self.lignes]),
            ("transformateurs", [t.id for t in self.transformateurs]),
            ("emplacements", [e.id for e in self.emplacements]),
        ):
            if doublons := _doublons(identifiants):
                erreurs.append(f"identifiants de {famille} en double : {', '.join(doublons)}")

        postes = {p.id for p in self.postes}
        for poste in self.postes:
            if poste.type not in self.types_postes:
                erreurs.append(f"poste {poste.id} : type inconnu {poste.type!r}")
        for ligne in self.lignes:
            for extremite in (ligne.poste_a, ligne.poste_b):
                if extremite not in postes:
                    erreurs.append(f"ligne {ligne.id} : poste inconnu {extremite!r}")
            if ligne.tension_kv not in self.niveaux_tension:
                erreurs.append(f"ligne {ligne.id} : tension {ligne.tension_kv} kV non déclarée")
        for poste in self.postes:
            for secours in poste.secours_depuis:
                if secours not in postes or secours == poste.id:
                    erreurs.append(f"poste {poste.id} : poste de secours invalide {secours!r}")
        for transfo in self.transformateurs:
            if transfo.poste_id not in postes:
                erreurs.append(f"transformateur {transfo.id} : poste inconnu {transfo.poste_id!r}")
        if erreurs:
            raise ValueError("\n".join(erreurs))
        return self

    @cached_property
    def postes_par_id(self) -> dict[str, Poste]:
        """Postes indexés par identifiant."""
        return {poste.id: poste for poste in self.postes}

    @cached_property
    def lignes_par_id(self) -> dict[str, Ligne]:
        """Lignes indexées par identifiant."""
        return {ligne.id: ligne for ligne in self.lignes}

    @cached_property
    def ids_sources(self) -> frozenset[str]:
        """Postes sources d'énergie (centrales, interconnexions)."""
        return frozenset(p.id for p in self.postes if self.types_postes[p.type].est_source)

    @cached_property
    def emplacements_par_id(self) -> dict[str, Emplacement]:
        """Emplacements de simulation indexés par identifiant."""
        return {emplacement.id: emplacement for emplacement in self.emplacements}

    def lignes_du_poste(self, poste_id: str) -> list[Ligne]:
        """Lignes raccordées à un poste."""
        return [ligne for ligne in self.lignes if poste_id in (ligne.poste_a, ligne.poste_b)]

    def transformateurs_du_poste(self, poste_id: str) -> list[Transformateur]:
        """Transformateurs installés dans un poste."""
        return [t for t in self.transformateurs if t.poste_id == poste_id]


# =============================================================================
# etats.yaml
# =============================================================================


class StyleTrait(ModeleConfig):
    """Style d'un trait de ligne sur le schéma."""

    couleur: str = Field(pattern=MOTIF_COULEUR)
    pointilles: str | None = Field(default=None, pattern=MOTIF_POINTILLES)


class DefinitionEtat(ModeleConfig):
    """Un état possible d'une ligne."""

    libelle: str
    description: str = ""
    en_service: bool
    style: StyleTrait


class ConfigEtats(ModeleConfig):
    """Contenu de ``etats.yaml`` : états des lignes et leur représentation."""

    etat_par_defaut: str
    etat_hors_service_simule: str
    etats: dict[str, DefinitionEtat] = Field(min_length=1)

    @model_validator(mode="after")
    def _verifier_etats_cites(self) -> ConfigEtats:
        erreurs: list[str] = []
        if self.etat_par_defaut not in self.etats:
            erreurs.append(f"etat_par_defaut inconnu : {self.etat_par_defaut!r}")
        simule = self.etats.get(self.etat_hors_service_simule)
        if simule is None:
            erreurs.append(f"etat_hors_service_simule inconnu : {self.etat_hors_service_simule!r}")
        elif simule.en_service:
            erreurs.append("etat_hors_service_simule doit désigner un état hors service")
        if erreurs:
            raise ValueError("\n".join(erreurs))
        return self

    def definition(self, etat: str) -> DefinitionEtat:
        """Définition d'un état ; celle de l'état par défaut si l'état est inconnu."""
        return self.etats.get(etat, self.etats[self.etat_par_defaut])

    def est_en_service(self, etat: str) -> bool:
        """Indique si une ligne dans cet état transporte de l'énergie."""
        return self.definition(etat).en_service


# =============================================================================
# couches.yaml
# =============================================================================


class Couche(ModeleConfig):
    """Couche affichable du schéma."""

    id: str = Field(pattern=MOTIF_IDENTIFIANT)
    libelle: str
    description: str = ""
    visible_par_defaut: bool = True


class ConfigCouches(ModeleConfig):
    """Contenu de ``couches.yaml`` : couches et visibilité initiale."""

    couches: list[Couche] = Field(min_length=1)

    @model_validator(mode="after")
    def _verifier_unicite(self) -> ConfigCouches:
        if doublons := _doublons(c.id for c in self.couches):
            raise ValueError(f"couches en double : {', '.join(doublons)}")
        return self

    @property
    def ids_visibles_par_defaut(self) -> list[str]:
        """Identifiants des couches visibles au démarrage."""
        return [c.id for c in self.couches if c.visible_par_defaut]


# =============================================================================
# contraintes.yaml
# =============================================================================

#: Variables utilisables dans le message d'une règle topologique.
VARIABLES_MESSAGE_TOPOLOGIE = frozenset({"id", "nom", "lignes"})


class Gravite(ModeleConfig):
    """Niveau de gravité d'une contrainte (rang élevé = plus grave)."""

    libelle: str
    couleur: str = Field(pattern=MOTIF_COULEUR)
    rang: int


class TypeContrainte(ModeleConfig):
    """Type de contrainte (limitation, poste en antenne…)."""

    libelle: str


class RegleTopologique(ModeleConfig):
    """Règle générique calculée sur le graphe du réseau."""

    actif: bool = True
    type: str
    gravite: str
    message: str

    @field_validator("message")
    @classmethod
    def _variables_connues(cls, message: str) -> str:
        variables = {champ for _, champ, _, _ in string.Formatter().parse(message) if champ}
        if inconnues := variables - VARIABLES_MESSAGE_TOPOLOGIE:
            raise ValueError(
                f"variables inconnues dans le message : {sorted(inconnues)} "
                "(autorisées : id, nom, lignes)"
            )
        return message


class ReglesTopologiques(ModeleConfig):
    """Règles topologiques disponibles."""

    poste_hors_tension: RegleTopologique
    poste_en_antenne: RegleTopologique


class ParametresContraintesTextuelles(ModeleConfig):
    """Affichage des contraintes textuelles importées (textes associés à une ligne)."""

    actif: bool = True
    type: str
    gravite: str


#: Variables utilisables dans le message de secours insuffisant.
VARIABLES_MESSAGE_SECOURS = frozenset({"id", "nom", "consommation", "reprise", "deficit"})


class ParametresSecours(ModeleConfig):
    """Analyse du secours d'un poste privé d'alimentation."""

    actif: bool = True
    mois_hiver: list[int] = Field(default_factory=lambda: [11, 12, 1, 2, 3])
    type: str
    gravite: str
    message: str

    @field_validator("mois_hiver")
    @classmethod
    def _mois_valides(cls, mois: list[int]) -> list[int]:
        if invalides := [m for m in mois if not 1 <= m <= 12]:
            raise ValueError(f"mois invalides : {invalides}")
        return mois

    @field_validator("message")
    @classmethod
    def _variables_connues(cls, message: str) -> str:
        variables = {champ for _, champ, _, _ in string.Formatter().parse(message) if champ}
        if inconnues := variables - VARIABLES_MESSAGE_SECOURS:
            raise ValueError(f"variables inconnues dans le message : {sorted(inconnues)}")
        return message


class Condition(ModeleConfig):
    """Déclencheur : toutes les lignes citées sont dans l'un des états cités."""

    lignes: list[str] = Field(min_length=1)
    etats: list[str] = Field(min_length=1)


class Impact(ModeleConfig):
    """Contrainte produite par une règle déclenchée."""

    type: str
    gravite: str
    message: str
    lignes: list[str] = Field(default_factory=list)
    postes: list[str] = Field(default_factory=list)
    valeur_mw: float | None = None


class Regle(ModeleConfig):
    """Règle métier « si … alors … »."""

    id: str = Field(pattern=MOTIF_IDENTIFIANT)
    description: str = ""
    si: Condition
    alors: list[Impact] = Field(min_length=1)


#: Éléments de contraintes.yaml qui citent un type et une gravité.
_AvecTypeEtGravite = RegleTopologique | ParametresContraintesTextuelles | ParametresSecours | Impact


class TypeCatastrophe(ModeleConfig):
    """Type de catastrophe naturelle simulable : zone d'effet et ouvrages qu'elle met hors service.

    Une catastrophe est un cercle posé sur la carte. Elle met hors service les postes situés
    dans le cercle (avec toutes leurs lignes) si ``touche_postes``, et les lignes dont le tracé
    le traverse si ``touche_lignes``. Avec ``bande_littorale_km``, seuls les ouvrages situés à
    moins de cette distance du rivage sont touchés (risques littoraux).
    """

    id: str = Field(pattern=MOTIF_IDENTIFIANT)
    libelle: str = Field(min_length=1)
    description: str = ""
    couleur: str = Field(pattern=MOTIF_COULEUR)
    rayon_km_defaut: float = Field(gt=0)
    rayon_km_min: float = Field(gt=0)
    rayon_km_max: float = Field(gt=0)
    touche_postes: bool = True
    touche_lignes: bool = True
    bande_littorale_km: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _rayons_coherents(self) -> TypeCatastrophe:
        if not self.rayon_km_min <= self.rayon_km_defaut <= self.rayon_km_max:
            raise ValueError(f"{self.id} : rayon_km_min <= rayon_km_defaut <= rayon_km_max attendu")
        if not (self.touche_postes or self.touche_lignes):
            raise ValueError(f"{self.id} : la catastrophe ne touche ni postes ni lignes")
        return self


def catastrophes_par_defaut() -> list[TypeCatastrophe]:
    """Catastrophes proposées quand ``contraintes.yaml`` n'en déclare aucune."""
    return [
        TypeCatastrophe(
            id="inondation_torrentielle",
            libelle="Inondation torrentielle",
            description="Crue soudaine : les postes en fond de vallée sont noyés.",
            couleur="#2f7fc1",
            rayon_km_defaut=8,
            rayon_km_min=2,
            rayon_km_max=30,
            touche_lignes=False,
        ),
        TypeCatastrophe(
            id="feu_foret",
            libelle="Feu de forêt",
            description="Les lignes qui traversent la zone sont déclenchées, les postes évacués.",
            couleur="#d9480f",
            rayon_km_defaut=10,
            rayon_km_min=2,
            rayon_km_max=40,
        ),
        TypeCatastrophe(
            id="mouvement_terrain",
            libelle="Mouvement de terrain",
            description="Glissement ou éboulement : pylônes et postes de la zone endommagés.",
            couleur="#8d6e3f",
            rayon_km_defaut=4,
            rayon_km_min=1,
            rayon_km_max=15,
        ),
        TypeCatastrophe(
            id="risque_littoral",
            libelle="Risque littoral",
            description="Submersion marine ou érosion : ouvrages proches du rivage touchés.",
            couleur="#17899b",
            rayon_km_defaut=15,
            rayon_km_min=5,
            rayon_km_max=60,
            bande_littorale_km=3,
        ),
    ]


class ReglesSimulation(ModeleConfig):
    """Règles d'exploitation vérifiées avant d'accepter un scénario de simulation."""

    interdire_isolement_source: bool = Field(
        default=True,
        description="Refuser une action qui laisserait une source reliée à aucun autre poste.",
    )
    message_source_isolee: str = Field(
        default="Action refusée : la source {nom} ({id}) serait isolée du réseau.",
        description="Message de refus. Variables : {id}, {nom}.",
    )
    catastrophes: list[TypeCatastrophe] = Field(
        default_factory=catastrophes_par_defaut,
        description="Catastrophes naturelles que l'on peut simuler sur la carte.",
    )

    @model_validator(mode="after")
    def _catastrophes_uniques(self) -> ReglesSimulation:
        identifiants = [c.id for c in self.catastrophes]
        if doublons := _doublons(identifiants):
            raise ValueError(f"catastrophes en double : {', '.join(doublons)}")
        return self


class ConfigContraintes(ModeleConfig):
    """Contenu de ``contraintes.yaml`` : catalogues et règles d'impact."""

    gravites: dict[str, Gravite] = Field(min_length=1)
    types: dict[str, TypeContrainte] = Field(min_length=1)
    regles_topologiques: ReglesTopologiques
    contraintes_textuelles: ParametresContraintesTextuelles | None = None
    secours: ParametresSecours | None = None
    simulation: ReglesSimulation = Field(default_factory=ReglesSimulation)
    regles: list[Regle] = Field(default_factory=list)

    @model_validator(mode="after")
    def _verifier_references(self) -> ConfigContraintes:
        erreurs: list[str] = []
        if doublons := _doublons(r.id for r in self.regles):
            erreurs.append(f"règles en double : {', '.join(doublons)}")

        topologiques = self.regles_topologiques
        references: list[tuple[str, _AvecTypeEtGravite]] = [
            ("regles_topologiques.poste_hors_tension", topologiques.poste_hors_tension),
            ("regles_topologiques.poste_en_antenne", topologiques.poste_en_antenne),
        ]
        if self.contraintes_textuelles is not None:
            references.append(("contraintes_textuelles", self.contraintes_textuelles))
        if self.secours is not None:
            references.append(("secours", self.secours))
        references += [(f"règle {r.id}", impact) for r in self.regles for impact in r.alors]
        for emplacement, element in references:
            if element.type not in self.types:
                erreurs.append(f"{emplacement} : type de contrainte inconnu {element.type!r}")
            if element.gravite not in self.gravites:
                erreurs.append(f"{emplacement} : gravité inconnue {element.gravite!r}")
        if erreurs:
            raise ValueError("\n".join(erreurs))
        return self

    def rang(self, gravite: str) -> int:
        """Rang d'une gravité (0 si inconnue)."""
        definition = self.gravites.get(gravite)
        return definition.rang if definition else 0


# =============================================================================
# imports.yaml
# =============================================================================

NatureFichier = Literal["periodes", "transits", "consommations"]
TypeImport = Literal["historique", "travaux", "transits", "consommations"]

#: Champs (obligatoires, facultatifs) attendus pour chaque nature de fichier.
CHAMPS_PAR_NATURE: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "periodes": (
        frozenset({"ligne_id", "debut", "etat"}),
        frozenset({"fin", "annotation", "reference"}),
    ),
    "transits": (frozenset({"ligne_id", "horodatage", "valeur_mw"}), frozenset()),
    "consommations": (frozenset({"poste_id", "semaine", "valeur_mw"}), frozenset()),
}

#: Nature de fichier attendue pour chaque type d'import.
NATURE_PAR_TYPE_IMPORT: dict[str, str] = {
    "historique": "periodes",
    "travaux": "periodes",
    "transits": "transits",
    "consommations": "consommations",
}


class FormatFichier(ModeleConfig):
    """Description d'un format de fichier importable (adaptateur configurable)."""

    description: str = ""
    nature: NatureFichier
    type: Literal["csv"] = "csv"
    separateur: str = Field(default=";", min_length=1, max_length=1)
    encodage: str = "utf-8-sig"
    format_date: str = "%Y-%m-%d %H:%M"
    decimal: Literal[".", ","] = "."
    colonnes: dict[str, str]
    valeurs_etat: dict[str, str] = Field(default_factory=dict)

    @field_validator("encodage")
    @classmethod
    def _encodage_connu(cls, encodage: str) -> str:
        try:
            codecs.lookup(encodage)
        except LookupError as erreur:
            raise ValueError(f"encodage inconnu : {encodage!r}") from erreur
        return encodage

    @model_validator(mode="after")
    def _verifier_colonnes(self) -> FormatFichier:
        obligatoires, facultatifs = CHAMPS_PAR_NATURE[self.nature]
        erreurs: list[str] = []
        if manquants := obligatoires - self.colonnes.keys():
            erreurs.append(f"colonnes obligatoires non décrites : {sorted(manquants)}")
        if inconnus := self.colonnes.keys() - obligatoires - facultatifs:
            erreurs.append(f"champs inconnus dans colonnes : {sorted(inconnus)}")
        if erreurs:
            raise ValueError("\n".join(erreurs))
        return self


class FeuillesReferenceEdf(ModeleConfig):
    """Noms des feuilles du classeur de référence EDF."""

    postes: str = "postes"
    lignes: str = "lignes"
    disponibilite_historique: str = "lignes_dispo_histo"
    disponibilite_prevue: str = "lignes_dispo_prev"
    evenements_prevus: str = "evenements_prev"
    transits: str = "lignes_puissance_histo"
    contraintes_texte: str = "contraintes_texte"
    consommations: str = "contrainte_postes_antenne"


class ColonnesReferenceEdf(ModeleConfig):
    """Noms des colonnes du classeur de référence EDF."""

    nom: str = "name"
    latitude: str = "Latitude"
    longitude: str = "Longitude"
    debut_evenement: str = "outage_begin"
    fin_evenement: str = "outage_end"
    duree_evenement: str = "duration_h"
    ligne_contrainte: str = "line"
    numero_contrainte: str = "constraint number"
    texte_contrainte: str = "texte"


class MatriceConsommations(ModeleConfig):
    """Repères (numéros de ligne Excel, à partir de 1) de la matrice des consommations."""

    ligne_reprise_hiver: int = Field(default=2, ge=1)
    ligne_reprise_ete: int = Field(default=3, ge=1)
    ligne_postes: int = Field(default=4, ge=1)
    premiere_ligne_semaines: int = Field(default=5, ge=1)


class ConfigReferenceEdf(ModeleConfig):
    """Import du classeur de référence EDF (scripts/importer_reference_edf.py)."""

    feuilles: FeuillesReferenceEdf = Field(default_factory=FeuillesReferenceEdf)
    colonnes: ColonnesReferenceEdf = Field(default_factory=ColonnesReferenceEdf)
    matrice_consommations: MatriceConsommations = Field(default_factory=MatriceConsommations)
    separateur_postes: str = Field(default="-", min_length=1)
    suffixes_circuits: list[str] = Field(default_factory=lambda: ["_A", "_B"])
    tension_kv: int = Field(default=90, gt=0)
    etat_indisponible: str = "consignee"
    hauteur_schema: float = Field(default=1300.0, gt=0)
    fond_geographique: Path | None = None
    emplacements_geographiques: Path | None = None
    ecart_min_postes: float = Field(
        default=40.0,
        ge=0,
        description="Distance minimale (unités du schéma) entre deux postes projetés.",
    )

    @field_validator("fond_geographique", "emplacements_geographiques")
    @classmethod
    def _resoudre_fond(cls, chemin: Path | None, info: ValidationInfo) -> Path | None:
        return _resoudre_depuis_racine(chemin, info) if chemin is not None else None


class ConfigImports(ModeleConfig):
    """Contenu de ``imports.yaml`` : formats de fichiers et format par défaut de chaque import."""

    formats: dict[str, FormatFichier] = Field(min_length=1)
    par_defaut: dict[TypeImport, str]
    reference_edf: ConfigReferenceEdf = Field(default_factory=ConfigReferenceEdf)

    @model_validator(mode="after")
    def _verifier_formats_par_defaut(self) -> ConfigImports:
        erreurs: list[str] = []
        for type_import, nature in NATURE_PAR_TYPE_IMPORT.items():
            nom = self.par_defaut.get(type_import)
            if nom is None:
                erreurs.append(f"par_defaut : aucun format pour l'import {type_import!r}")
            elif nom not in self.formats:
                erreurs.append(f"par_defaut.{type_import} : format inconnu {nom!r}")
            elif self.formats[nom].nature != nature:
                erreurs.append(
                    f"par_defaut.{type_import} : le format {nom!r} n'est pas de nature {nature!r}"
                )
        if erreurs:
            raise ValueError("\n".join(erreurs))
        return self


# =============================================================================
# Configuration complète
# =============================================================================


# =============================================================================
# couts.yaml (facultatif)
# =============================================================================


class TypeLiaison(ModeleConfig):
    """Type de liaison proposé à la création d'une ligne, et son coût au km par tension."""

    libelle: str
    cout_km: dict[int, float] = Field(min_length=1, description="Tension (kV) → coût par km.")

    def cout_pour(self, tension_kv: int) -> float:
        """Coût au km pour une tension ; à défaut, celui de la tension déclarée la plus proche."""
        return (
            self.cout_km.get(tension_kv)
            or self.cout_km[min(self.cout_km, key=lambda kv: abs(kv - tension_kv))]
        )


class TronconMaritime(ModeleConfig):
    """Tronçon hors du contour de l'île : câble sous-marin."""

    libelle: str = "Traversée maritime"
    cout_km: dict[int, float] = Field(default_factory=lambda: {90: 2.5})
    alerte: str | None = None

    def cout_pour(self, tension_kv: int) -> float:
        return TypeLiaison(libelle=self.libelle, cout_km=self.cout_km).cout_pour(tension_kv)


class CategorieZone(ModeleConfig):
    """Catégorie de zones protégées : natures de la couche IGN regroupées, et surcoût."""

    libelle: str
    natures: list[str] = Field(min_length=1)
    multiplicateur: dict[str, float] = Field(description="Type de liaison → multiplicateur.")
    alerte: str | None = None


class ClasseRelief(ModeleConfig):
    """Classe de relief selon le dénivelé cumulé par km (la dernière n'a pas de borne)."""

    libelle: str
    jusqu_a_m_par_km: float | None = None
    multiplicateur: float = Field(gt=0)


class ParametresRelief(ModeleConfig):
    """Profil altimétrique du tracé (API de calcul altimétrique de la Géoplateforme IGN)."""

    actif: bool = True
    url: str = "https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevationLine.json"
    ressource: str = "ign_rge_alti_wld"
    echantillons: int = Field(default=50, ge=2, le=200)
    delai_s: float = Field(default=5, gt=0)
    classes: list[ClasseRelief] = Field(
        default_factory=lambda: [
            ClasseRelief(libelle="Relief non pris en compte", multiplicateur=1)
        ]
    )

    def classe(self, m_par_km: float) -> ClasseRelief:
        """Classe correspondant à un dénivelé cumulé par km."""
        for classe in self.classes:
            if classe.jusqu_a_m_par_km is None or m_par_km <= classe.jusqu_a_m_par_km:
                return classe
        return self.classes[-1]


class FichiersGeographiques(ModeleConfig):
    """Données géographiques utilisées par l'estimation (GeoJSON, WGS84)."""

    contour: Path | None = None
    zones_protegees: Path | None = None

    @field_validator("contour", "zones_protegees")
    @classmethod
    def _resoudre(cls, chemin: Path | None, info: ValidationInfo) -> Path | None:
        return _resoudre_depuis_racine(chemin, info) if chemin is not None else None


def _types_liaison_par_defaut() -> dict[str, TypeLiaison]:
    return {"aerienne": TypeLiaison(libelle="Aérienne", cout_km={90: 0.3})}


class ConfigCouts(ModeleConfig):
    """Contenu de ``couts.yaml`` : estimation indicative du coût d'une nouvelle liaison."""

    devise: str = "M€"
    coefficient_detour: float = Field(default=1.2, ge=1)
    pas_echantillonnage_km: float = Field(default=0.25, gt=0)
    types_liaison: dict[str, TypeLiaison] = Field(
        default_factory=_types_liaison_par_defaut, min_length=1
    )
    mer: TronconMaritime = Field(default_factory=TronconMaritime)
    zones: dict[str, CategorieZone] = Field(default_factory=dict)
    relief: ParametresRelief = Field(default_factory=lambda: ParametresRelief(actif=False))
    fichiers: FichiersGeographiques = Field(default_factory=FichiersGeographiques)

    @model_validator(mode="after")
    def _verifier_multiplicateurs(self) -> ConfigCouts:
        erreurs = [
            f"zones.{nom} : type de liaison inconnu {type_liaison!r}"
            for nom, categorie in self.zones.items()
            for type_liaison in categorie.multiplicateur
            if type_liaison not in self.types_liaison
        ]
        if erreurs:
            raise ValueError("\n".join(erreurs))
        return self

    @property
    def type_par_defaut(self) -> str:
        """Premier type de liaison déclaré."""
        return next(iter(self.types_liaison))


# =============================================================================
# opendata.yaml (facultatif)
# =============================================================================


class FichiersOpenData(ModeleConfig):
    """Fichiers produits par scripts/telecharger_opendata_corse.py (absents : ignorés)."""

    consommation_communes: Path | None = None
    production_horaire: Path | None = None
    production_annuelle: Path | None = None
    production_installee: Path | None = None
    reseau_hta: Path | None = None
    relief: Path | None = None
    orthophoto: Path | None = None

    @field_validator("*")
    @classmethod
    def _resoudre(cls, chemin: Path | None, info: ValidationInfo) -> Path | None:
        return _resoudre_depuis_racine(chemin, info) if chemin is not None else None


class ParametresTempsReel(ModeleConfig):
    """Jeux lus en direct sur le portail (production en temps réel, signal eCorsicaWatt)."""

    actif: bool = False
    url_production: str | None = None
    url_ecorsicawatt: str | None = None
    delai_s: float = Field(default=5, gt=0)
    cache_s: float = Field(default=600, ge=0)


class Filiere(ModeleConfig):
    """Filière de production : affichage, caractère renouvelable, filières du registre."""

    libelle: str
    couleur: str = Field(pattern=MOTIF_COULEUR)
    couleur_sombre: str | None = Field(default=None, pattern=MOTIF_COULEUR)
    enr: bool = False
    registre: list[str] = Field(default_factory=list)


class StyleHta(ModeleConfig):
    """Style d'une nature de ligne HTA (aérien, souterrain) sur la carte."""

    libelle: str
    couleur: str = Field(pattern=MOTIF_COULEUR)
    pointilles: str | None = Field(default=None, pattern=MOTIF_POINTILLES)


class ConfigOpenData(ModeleConfig):
    """Contenu de ``opendata.yaml`` : données ouvertes d'EDF Corse."""

    fichiers: FichiersOpenData = Field(default_factory=FichiersOpenData)
    temps_reel: ParametresTempsReel = Field(default_factory=ParametresTempsReel)
    filieres: dict[str, Filiere] = Field(default_factory=dict)
    reseau_hta: dict[str, StyleHta] = Field(default_factory=dict)


class Configuration(ModeleConfig):
    """Configuration complète de l'application (tous les fichiers YAML)."""

    application: ConfigApplication
    reseau: ConfigReseau
    etats: ConfigEtats
    couches: ConfigCouches
    contraintes: ConfigContraintes
    imports: ConfigImports
    couts: ConfigCouts = Field(default_factory=ConfigCouts)
    opendata: ConfigOpenData = Field(default_factory=ConfigOpenData)

    @model_validator(mode="after")
    def _verifier_references_croisees(self) -> Configuration:
        erreurs: list[str] = []
        lignes = self.reseau.lignes_par_id
        postes = self.reseau.postes_par_id
        etats = self.etats.etats

        for regle in self.contraintes.regles:
            # (problème signalé, valeur citée, valeurs connues)
            references = [("ligne inconnue", i, lignes) for i in regle.si.lignes]
            references += [("état inconnu", e, etats) for e in regle.si.etats]
            for impact in regle.alors:
                references += [("ligne cible inconnue", i, lignes) for i in impact.lignes]
                references += [("poste cible inconnu", i, postes) for i in impact.postes]
            erreurs += [
                f"contraintes.yaml, règle {regle.id} : {probleme} {valeur!r}"
                for probleme, valeur, connues in references
                if valeur not in connues
            ]

        for nom, format_fichier in self.imports.formats.items():
            for valeur, etat in format_fichier.valeurs_etat.items():
                if etat not in etats:
                    erreurs.append(f"imports.yaml, {nom} : {valeur!r} → état inconnu {etat!r}")
        indisponible = self.imports.reference_edf.etat_indisponible
        if indisponible not in etats or etats[indisponible].en_service:
            erreurs.append(
                f"imports.yaml, reference_edf.etat_indisponible : {indisponible!r} "
                "doit être un état hors service"
            )
        if erreurs:
            raise ValueError("\n".join(erreurs))
        return self
