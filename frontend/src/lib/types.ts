/**
 * Types des données échangées avec l'API (miroir des modèles Pydantic du backend :
 * backend/app/models/). Les dates sont des chaînes ISO 8601 en heure locale, sans fuseau.
 */

import type { Catastrophe } from './catastrophe';

export type Source = 'historique' | 'previsionnel' | 'defaut' | 'simulation';
export type Symbole = 'cercle' | 'carre' | 'losange' | 'triangle';
export type PositionEtiquette = 'droite' | 'gauche' | 'haut' | 'bas';
export type Saison = 'hiver' | 'ete';
export type Point = [number, number];

// --- Paramètres d'affichage (GET /api/config) -------------------------------------------

export interface DefinitionEtat {
  libelle: string;
  description: string;
  en_service: boolean;
  style: { couleur: string; pointilles: string | null };
}

export interface Couche {
  id: string;
  libelle: string;
  description: string;
  visible_par_defaut: boolean;
}

export interface TypePoste {
  libelle: string;
  symbole: Symbole;
  est_source: boolean;
}

export interface NiveauTension {
  libelle: string;
  epaisseur: number;
}

export interface Gravite {
  libelle: string;
  couleur: string;
  rang: number;
}

export interface PlageDonnees {
  debut: string | null;
  fin: string | null;
}

export type CouvertureReference = Partial<
  Record<'historique' | 'previsionnel', { debut: string; fin: string }[]>
>;

export interface ConfigPublique {
  nom_application: string;
  nom_reseau: string;
  maintenant: string;
  etat_par_defaut: string;
  etats: Record<string, DefinitionEtat>;
  couches: Couche[];
  types_postes: Record<string, TypePoste>;
  niveaux_tension: Record<string, NiveauTension>;
  gravites: Record<string, Gravite>;
  types_contraintes: Record<string, { libelle: string }>;
  periodes: PlageDonnees;
  transits: PlageDonnees;
  couverture_reference: CouvertureReference | null;
  regles_simulation: {
    interdire_isolement_source: boolean;
    message_source_isolee: string;
    catastrophes: TypeCatastrophe[];
  };
  /** Bornes de la planification assistée des travaux (application.yaml). */
  planification: ParametresPlanification;
  /** Pénalités et seuils de la jauge de santé du réseau (application.yaml). */
  sante_reseau: ParametresSanteReseau;
  /** Types de liaison proposés à la création d'une ligne (le premier par défaut). */
  liaisons: { devise: string; types: Record<string, string>; coefficient_detour: number };
}

/** Bornes de la planification assistée des travaux. */
export interface ParametresPlanification {
  horizon_max_jours: number;
  duree_max_jours: number;
  /** Heure d'évaluation de chaque journée (« HH:MM:SS »). */
  heure_echantillon: string;
  creneaux_max: number;
  lignes_max: number;
}

/** Paramètres de la jauge de santé du réseau. */
export interface ParametresSanteReseau {
  penalite_poste_hors_tension: number;
  penalite_risque_n1: number;
  penalite_secours_insuffisant: number;
  penalite_ligne_indisponible: number;
  seuil_bon: number;
  seuil_vigilance: number;
}

/** Type de catastrophe naturelle simulable (contraintes.yaml › simulation › catastrophes). */
export interface TypeCatastrophe {
  id: string;
  libelle: string;
  description: string;
  couleur: string;
  rayon_km_defaut: number;
  rayon_km_min: number;
  rayon_km_max: number;
  touche_postes: boolean;
  touche_lignes: boolean;
  bande_littorale_km: number | null;
}

// --- Topologie (GET /api/reseau) ------------------------------------------------------------

export interface Poste {
  id: string;
  nom: string;
  type: string;
  tension_kv: number;
  x: number | null;
  y: number | null;
  etiquette: PositionEtiquette;
  latitude: number | null;
  longitude: number | null;
  reprise_mw: Partial<Record<Saison, number>>;
}

export interface LigneTracee {
  id: string;
  nom: string;
  poste_a: string;
  poste_b: string;
  tension_kv: number;
  longueur_km: number | null;
  via: Point[];
  trace: Point[];
}

export interface Transformateur {
  id: string;
  poste_id: string;
  nom: string;
  primaire_kv: number;
  secondaire_kv: number;
  puissance_mva: number;
}

export interface Reseau {
  nom: string;
  postes: Poste[];
  lignes: LigneTracee[];
  transformateurs: Transformateur[];
  fond_carte: {
    attribution: string;
    source: string;
    polygones: Point[][][];
  } | null;
  emplacements: Emplacement[];
}

/** Emplacement fixe (commune) où la simulation peut créer un poste. */
export interface Emplacement {
  id: string;
  nom: string;
  x: number;
  y: number;
  population: number | null;
  /** Consommation annuelle de la commune (open data EDF Corse), en MWh. */
  consommation_mwh_an?: number | null;
  annee_consommation?: number | null;
}

// --- Ouvrages ajoutés par une simulation (POST /api/simulation) ----------------------------

export interface PosteAjoute {
  id: string;
  emplacement_id: string;
  type: string;
  tension_kv: number;
  /** Nom saisi (sinon : celui de l'emplacement). */
  nom?: string | null;
  /** Consommation de référence (MW), la même chaque semaine. */
  consommation_mw?: number | null;
  /** Capacité de reprise du secours par saison (MW). */
  reprise_mw?: Partial<Record<Saison, number>>;
}

export interface LigneAjoutee {
  id: string;
  poste_a: string;
  poste_b: string;
  tension_kv: number;
  /** Type de liaison de couts.yaml (aerienne, souterraine…). */
  type_liaison?: string | null;
}

// --- Estimation du coût des lignes ajoutées (EtatReseau.estimations) ------------------------

export interface ZoneTraversee {
  categorie: string;
  libelle: string;
  km: number;
  multiplicateur: number;
  noms: string[];
}

export interface ReliefLigne {
  denivele_cumule_m: number;
  m_par_km: number;
  altitude_max_m: number;
  classe: string;
  multiplicateur: number;
}

export interface EstimationCout {
  ligne_id: string;
  type_liaison: string;
  libelle_type: string;
  tension_kv: number;
  distance_directe_km: number | null;
  longueur_km: number | null;
  km_mer: number;
  zones: ZoneTraversee[];
  relief: ReliefLigne | null;
  cout: number | null;
  devise: string;
  geographie_connue: boolean;
  alertes: string[];
}

// --- Situation du réseau (GET /api/etat, POST /api/simulation) ----------------------------

export interface EtatLigne {
  ligne_id: string;
  etat: string;
  en_service: boolean;
  source: Source;
  annotation: string | null;
  reference: string | null;
  debut: string | null;
  fin: string | null;
}

export interface Contrainte {
  id: string;
  type: string;
  gravite: string;
  message: string;
  origine: 'regle' | 'topologie' | 'texte' | 'secours';
  regle_id: string | null;
  lignes_declenchantes: string[];
  lignes: string[];
  postes: string[];
  valeur_mw: number | null;
}

export interface FenetreContrainte {
  contrainte: Contrainte;
  debut: string;
  fin: string;
}

export interface BilanSecours {
  poste_id: string;
  consommation_mw: number | null;
  reprise_mw: number | null;
  deficit_mw: number | null;
  statut: 'couvert' | 'partiel' | 'aucun' | 'inconnu';
}

export interface RisqueN1 {
  ligne_id: string;
  postes_coupes: string[];
  bilans: BilanSecours[];
  deficit_total_mw: number | null;
}

export interface EtatReseau {
  instant: string;
  maintenant: string;
  temporalite: 'historique' | 'previsionnel' | null;
  simulation: boolean;
  lignes: EtatLigne[];
  contraintes: Contrainte[];
  analyse_n1_disponible: boolean;
  risques_n1: RisqueN1[];
  secours: BilanSecours[];
  /** Coût estimé des lignes ajoutées (simulation). */
  estimations: EstimationCout[];
}

// --- Réalimentation (POST /api/realimentation) --------------------------------------------

export interface EtapeChemin {
  ligne_id: string;
  depuis: string;
  vers: string;
  a_fermer: boolean;
  etat_actuel: string;
  longueur_km: number | null;
  transit_mw: number | null;
  charge_estimee_mw: number | null;
  capacite_mw: number | null;
  surcharge: 'ok' | 'surcharge' | 'inconnue';
}

export interface ContrainteChemin {
  contrainte: Contrainte;
  nouvelle: boolean;
}

export interface PropositionRealimentation {
  rang: number;
  postes: string[];
  source_id: string;
  etapes: EtapeChemin[];
  lignes_a_fermer: string[];
  manoeuvres: number;
  longueur_km: number;
  postes_realimentes: string[];
  postes_restant_hors_tension: string[];
  charge_reprise_mw: number | null;
  contraintes: ContrainteChemin[];
  surcharges: string[];
}

export interface Realimentation {
  instant: string;
  poste_id: string;
  simulation: boolean;
  statut: 'deja_alimente' | 'chemin_trouve' | 'aucun_chemin';
  propositions: PropositionRealimentation[];
}

export interface ChangementLigne {
  ligne_id: string;
  avant: EtatLigne;
  apres: EtatLigne;
  etat_modifie: boolean;
  annotation_modifiee: boolean;
}

export interface DiffReseau {
  t1: string;
  t2: string;
  donnees_disponibles: boolean;
  changements: ChangementLigne[];
  contraintes_apparues: Contrainte[];
  contraintes_disparues: Contrainte[];
  nb_contraintes_maintenues: number;
  /** Lignes présentes seulement dans la seconde situation (ouvrages simulés). */
  lignes_ajoutees: string[];
}

// --- Simulations sauvegardées (GET/POST/DELETE /api/scenarios) -----------------------------

/** Actions d'un scénario de simulation, sans l'instant auquel il s'applique. */
export interface ContenuScenario {
  lignes_hors_service: string[];
  lignes_en_service: string[];
  postes_ajoutes: PosteAjoute[];
  lignes_ajoutees: LigneAjoutee[];
  /** Catastrophes simulées (zones et lignes touchées). */
  catastrophes: Catastrophe[];
}

export interface ScenarioSauvegarde {
  id: number;
  nom: string;
  instant: string;
  cree_le: string;
  scenario: ContenuScenario;
}

export interface ComparaisonScenario {
  scenario: ScenarioSauvegarde;
  /** Situation simulée, à l'instant du scénario. */
  etat: EtatReseau;
  /** Situation réelle à t → situation simulée. */
  diff: DiffReseau;
}

export interface Transit {
  ligne_id: string;
  horodatage: string;
  valeur_mw: number;
}

export interface TransitsReseau {
  instant: string;
  transits: Transit[];
}

export interface PeriodeEtat {
  ligne_id: string;
  debut: string;
  fin: string | null;
  etat: string;
  annotation: string | null;
  reference: string | null;
  source: 'historique' | 'previsionnel';
}

export type CategorieEvenement = 'consignation' | 'indisponibilite' | 'etat_special';

export interface EvenementVisualisation extends PeriodeEtat {
  categorie: CategorieEvenement;
}

export interface DonneesVisualisation {
  consommations: { poste_id: string; semaine: number; valeur_mw: number }[];
  evenements: EvenementVisualisation[];
  plages_hors_service: { ligne_id: string; debut: string; fin: string }[];
}

export interface CopieHorsConnexion {
  version: 1;
  generee_le: string;
  debut: string;
  fin: string;
  config: ConfigPublique;
  reseau: Reseau;
  situations: EtatReseau[];
  evenements: PeriodeEtat[];
  visualisation: DonneesVisualisation;
  schemas: Record<string, SchemaPoste>;
  transits: Record<string, { secondes: number[]; puissances_mw: number[] }>;
  validite_transits_secondes: number;
}

// --- Sous-schéma d'un poste (GET /api/postes/{id}/schema) ---------------------------------

export interface SchemaPoste {
  poste: Poste;
  type_libelle: string;
  instant: string;
  largeur: number;
  hauteur: number;
  barres: { tension_kv: number; y: number; x_debut: number; x_fin: number }[];
  departs: {
    ligne_id: string;
    nom: string;
    vers_poste_id: string;
    vers_poste_nom: string;
    tension_kv: number;
    etat: string;
    en_service: boolean;
    x: number;
    y_barre: number;
    y_extremite: number;
  }[];
  transformateurs: {
    id: string;
    nom: string;
    puissance_mva: number;
    primaire_kv: number;
    secondaire_kv: number;
    x: number;
    y_primaire: number;
    y_secondaire: number;
  }[];
  contraintes: Contrainte[];
}

// --- Imports ---------------------------------------------------------------------------

export type TypeImport = 'historique' | 'travaux' | 'transits' | 'consommations';

export interface RapportImport {
  type_import: TypeImport;
  fichier: string;
  format: string;
  nb_lignes_lues: number;
  nb_enregistrements: number;
  remplacement: boolean;
  avertissements: string[];
}

// --- Système électrique et couches open data (GET /api/systeme, /api/opendata/…) -----------

export interface ParFiliere {
  filiere: string;
  libelle: string;
  couleur: string;
  couleur_sombre: string | null;
  mw: number;
  /** Part du total, en %. */
  part: number;
}

export interface ProductionElectrique {
  /** temps_reel / mesure_horaire : mesure de l'instant ; reference : même jour, dernière année. */
  source: 'temps_reel' | 'mesure_horaire' | 'reference';
  date_mesure: string;
  total_mw: number;
  filieres: ParFiliere[];
  part_enr: number | null;
  cout_eur_mwh: number | null;
}

export interface SystemeElectrique {
  instant: string;
  production: ProductionElectrique | null;
  ecorsicawatt: {
    date: string;
    texte: string;
    couleur: string;
    etat_recharge: string | null;
    taux_recharge_conseille: number | null;
  } | null;
  annuel: {
    annee: number;
    total_gwh: number;
    part_enr: number | null;
    co2_kt: number | null;
  } | null;
  attribution: string;
}

export interface ProductionCommune {
  commune: string;
  x: number;
  y: number;
  installations: number;
  total_mw: number;
  filieres: ParFiliere[];
}

export interface ReseauHta {
  styles: Record<string, { libelle: string; couleur: string; pointilles: string | null }>;
  traces: { nature: 'aerien' | 'souterrain'; points: Point[] }[];
}

// --- Vue 3D (GET /api/carte3d) ----------------------------------------------------------------

export interface Carte3D {
  instant: string;
  relief: {
    x_min: number;
    y_min: number;
    pas_x: number;
    pas_y: number;
    nx: number;
    ny: number;
    altitudes_m: number[];
    unites_par_metre: number;
    attribution: string;
    orthophoto: {
      url: string;
      x_min: number;
      y_min: number;
      x_max: number;
      y_max: number;
      attribution: string;
    } | null;
  } | null;
  postes: Poste3D[];
  lignes: Ligne3D[];
  /** Instant de référence quand l'instant demandé n'a pas de transit mesuré. */
  transits_de_reference: string | null;
  /** Nom de la simulation sauvegardée affichée, sinon null (situation réelle). */
  scenario: string | null;
}

export interface Poste3D {
  id: string;
  nom: string;
  x: number;
  y: number;
  source: boolean;
  alimente: boolean;
  puissance_mw: number | null;
  /** Poste ajouté par la simulation affichée. */
  simule: boolean;
}

export interface Ligne3D {
  id: string;
  poste_a: string;
  poste_b: string;
  en_service: boolean;
  couleur: string;
  /** Positif de poste_a vers poste_b. */
  transit_mw: number | null;
  /** Ligne ajoutée par la simulation affichée. */
  simule: boolean;
}

// --- Planification des travaux (POST /api/planification) ------------------------------------

export interface JourPlanification {
  /** Jour au format AAAA-MM-JJ. */
  jour: string;
  evaluable: boolean;
  interdit: boolean;
  motif: string | null;
  /** Points de risque ajoutés par les travaux ce jour-là. */
  surcout: number;
  score_avec_travaux: number | null;
  risques_n1: number;
  postes_hors_tension: number;
}

export interface CreneauTravaux {
  debut: string;
  /** Dernier jour des travaux (inclus). */
  fin: string;
  surcout_total: number;
  score_pire_jour: number;
  risques_n1_max: number;
  postes_hors_tension_max: number;
}

export interface PlanTravaux {
  lignes: string[];
  duree_jours: number;
  debut: string;
  fin: string;
  jours: JourPlanification[];
  /** Le moins risqué d'abord : le premier est recommandé. */
  creneaux: CreneauTravaux[];
  pire_surcout: number;
}
