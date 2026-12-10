/**
 * État global de l'interface (runes Svelte 5) et actions qui le modifient.
 *
 * Les composants lisent `app` et appellent les fonctions exportées ; les appels à l'API
 * sont regroupés ici. Une requête en cours est annulée dès qu'une plus récente part
 * (déplacement rapide sur la frise), pour n'afficher que la dernière réponse.
 */

import { api, ErreurApi, messageErreur } from './api';
import { evaluerImpact } from './catastrophe';
import { accesLocal } from './accesLocal.svelte';
import { annuler, enregistrer, nouvelHistorique, retablir, type Historique } from './historique';
import {
  ajouterLigne,
  ajouterPoste,
  basculerLigne,
  ajouterCatastrophe,
  modifierLigne,
  modifierPoste,
  type DetailsLigne,
  type DetailsPoste,
  contenuScenario,
  etendreReseau,
  lignesSinistrees,
  mettrePosteHorsTension,
  refusIsolement,
  requeteSimulation,
  retirerCatastrophe,
  retirerPoste,
  scenarioVide,
  type OutilCarte,
  type Scenario,
} from './scenario';
import { decaler, heurePleine } from './temps';
import type {
  ConfigPublique,
  CopieHorsConnexion,
  DiffReseau,
  EtatReseau,
  FenetreContrainte,
  PeriodeEtat,
  Realimentation,
  ProductionCommune,
  Reseau,
  ReseauHta,
  ScenarioSauvegarde,
  SystemeElectrique,
  TransitsReseau,
  TypeCatastrophe,
} from './types';

export type Mode = 'exploration' | 'comparaison' | 'simulation' | 'visualisation';
export type VueComparaison = 'superposee' | 'cote-a-cote';

/** Élément choisi sur le schéma, avec la position du clic (pour placer la fenêtre de détail). */
export interface Selection {
  type: 'ligne' | 'poste';
  id: string;
  x: number;
  y: number;
}

/** Délai avant de rafraîchir après un changement (évite une requête par cran de la frise). */
const DELAI_RAFRAICHISSEMENT_MS = 120;
export const app = $state({
  config: null as ConfigPublique | null,
  /** Réseau réel, tel que décrit par la configuration. */
  reseauBase: null as Reseau | null,
  /** Réseau dessiné : le réseau réel, complété en simulation par les ouvrages ajoutés. */
  reseau: null as Reseau | null,
  /** Instant observé (« AAAA-MM-JJTHH:MM »). */
  instant: '',
  etat: null as EtatReseau | null,
  transits: null as TransitsReseau | null,
  evenements: [] as PeriodeEtat[],
  fenetreEvenements: null as { debut: string; fin: string } | null,
  fenetresContraintes: [] as FenetreContrainte[],
  fenetreContraintes: null as { debut: string; fin: string } | null,
  couches: {} as Record<string, boolean>,
  mode: 'exploration' as Mode,
  selection: null as Selection | null,
  /**
   * Demande de recentrage de la carte principale sur un ouvrage (zoom animé) ; le numéro
   * change à chaque demande, même répétée sur le même ouvrage.
   */
  focusCarte: null as { type: 'ligne' | 'poste'; id: string; numero: number } | null,
  posteDetaille: null as string | null,
  comparaison: {
    instant2: '',
    vue: 'superposee' as VueComparaison,
    diff: null as DiffReseau | null,
    etat2: null as EtatReseau | null,
    /** Simulation sauvegardée comparée à la situation réelle (sinon : second instant). */
    scenarioId: null as number | null,
    scenario: null as ScenarioSauvegarde | null,
  },
  /** Système électrique de l'île à l'instant affiché (open data EDF Corse). */
  systeme: null as SystemeElectrique | null,
  /** Couches open data, chargées à la première activation. */
  opendata: {
    production: null as ProductionCommune[] | null,
    hta: null as ReseauHta | null,
  },
  /** Simulations sauvegardées (du plus récent au plus ancien). */
  scenarios: [] as ScenarioSauvegarde[],
  simulation: {
    /** Scénario courant (historique.present), avec annuler / rétablir. */
    historique: nouvelHistorique(scenarioVide()) as Historique<Scenario>,
    /** Dernier historique accepté par le serveur (restauré si une action est refusée). */
    accepte: nouvelHistorique(scenarioVide()) as Historique<Scenario>,
    /** Outil actif sur la carte : la sélection (détails) par défaut, pas les ciseaux. */
    outil: 'selection' as OutilCarte,
    /** Mode « ajouter une ligne » : premier poste choisi. */
    posteEnAttente: null as string | null,
    /** Outil « catastrophe » : type choisi et rayon de la zone d'effet (km). */
    catastrophe: { type: '', rayonKm: 0 },
    /** Formulaire de tracé (ou de modification) d'une ligne ajoutée, s'il est ouvert. */
    formulaireLigne: null as { posteA: string; posteB: string; ligneId: string | null } | null,
    /** Formulaire de pose (ou de modification) d'un poste ajouté, s'il est ouvert. */
    formulairePoste: null as { emplacementId: string; posteId: string | null } | null,
    /** Outil « ajouter un poste » : nom de commune saisi dans la barre de recherche. */
    recherche: '',
    /** Dernier refus (règle d'exploitation ou erreur du serveur). */
    message: null as string | null,
  },
  /** Recherche d'un chemin de réalimentation (valable pour la situation affichée). */
  realimentation: {
    posteId: null as string | null,
    resultat: null as Realimentation | null,
    /** Index de la proposition affichée sur le schéma. */
    choix: 0,
    chargement: false,
    erreur: null as string | null,
  },
  chargement: false,
  erreur: null as string | null,
});

let minuterie: ReturnType<typeof setTimeout> | undefined;
let controleur: AbortController | null = null;
let controleurFenetreContraintes: AbortController | null = null;
let chargementFenetreContraintes: { debut: string; fin: string; promesse: Promise<void> } | null =
  null;

function dateCouverte(instant: string, config: ConfigPublique): boolean {
  const couverture = config.couverture_reference;
  return (
    !couverture ||
    Object.values(couverture).some((plages) =>
      plages.some(({ debut, fin }) => debut.slice(0, 16) <= instant && instant < fin.slice(0, 16)),
    )
  );
}

/** Chargement initial à l'heure courante ou à une date couverte par le classeur. */
export async function initialiser(copie?: CopieHorsConnexion): Promise<void> {
  const [config, reseau] = copie
    ? [copie.config, copie.reseau]
    : await Promise.all([api.config(), api.reseau()]);
  app.config = config;
  app.reseauBase = reseau;
  app.reseau = reseauAffiche();
  app.fenetreEvenements = null;
  app.erreur = null;
  if (!copie) void chargerScenarios();
  const dansCopie = (instant: string) =>
    !copie || (instant >= copie.debut.slice(0, 16) && instant < copie.fin.slice(0, 16));
  if (app.instant && dansCopie(app.instant)) {
    if (!dansCopie(app.comparaison.instant2)) app.comparaison.instant2 = app.instant;
    planifierRafraichissement();
    return;
  }
  app.couches = Object.fromEntries(config.couches.map((c) => [c.id, c.visible_par_defaut]));
  const debutAnneeInitiale = '2025-01-01T00:00';
  const finAnneeInitiale = '2026-01-01T00:00';
  const plages2025 = Object.values(config.couverture_reference ?? {})
    .flat()
    .filter(
      ({ debut, fin }) =>
        debut.slice(0, 16) < finAnneeInitiale && fin.slice(0, 16) > debutAnneeInitiale,
    )
    .sort((a, b) => a.debut.localeCompare(b.debut));
  const instant2025 = plages2025[0]
    ? plages2025[0].debut.slice(0, 16) > debutAnneeInitiale
      ? plages2025[0].debut.slice(0, 16)
      : debutAnneeInitiale
    : debutAnneeInitiale;
  const previsionnel = config.couverture_reference?.previsionnel?.[0];
  app.instant = copie && !dansCopie(instant2025) ? copie.debut.slice(0, 16) : instant2025;
  const lendemain = decaler(app.instant, 24);
  app.comparaison.instant2 =
    dansCopie(lendemain) && dateCouverte(lendemain, config)
      ? lendemain
      : previsionnel && dansCopie(previsionnel.debut.slice(0, 16))
        ? previsionnel.debut.slice(0, 16)
        : app.instant;
}

export function viderSession(): void {
  controleur?.abort();
  clearTimeout(minuterie);
  effacerRealimentation();
  const historique = nouvelHistorique(scenarioVide());
  Object.assign(app, {
    config: null,
    reseauBase: null,
    reseau: null,
    instant: '',
    etat: null,
    transits: null,
    evenements: [],
    fenetreEvenements: null,
    mode: 'exploration',
    selection: null,
    posteDetaille: null,
    chargement: false,
    erreur: null,
  });
  Object.assign(app.comparaison, { instant2: '', etat2: null, diff: null, vue: 'superposee' });
  Object.assign(app.simulation, {
    historique,
    accepte: historique,
    outil: 'selection',
    posteEnAttente: null,
    recherche: '',
    message: null,
  });
}

/** Demande un rafraîchissement (regroupe les changements rapprochés). */
export function planifierRafraichissement(): void {
  effacerRealimentation(); // la situation change : le chemin trouvé n'est plus valable
  clearTimeout(minuterie);
  minuterie = setTimeout(() => void rafraichir(), DELAI_RAFRAICHISSEMENT_MS);
}

async function rafraichir(): Promise<void> {
  controleur?.abort();
  if (!app.config || !app.instant || app.mode === 'visualisation') {
    app.chargement = false;
    return;
  }
  controleur = new AbortController();
  const { signal } = controleur;
  const t = app.instant;
  if (app.etat?.instant.slice(0, 16) !== t) {
    app.etat = null;
    app.transits = null;
  }
  app.chargement = true;
  const historique = app.simulation.historique;
  const simulation = app.mode === 'simulation' && dateCouverte(t, app.config);
  try {
    if (simulation) {
      const corps = requeteSimulation($state.snapshot(historique.present), t);
      app.etat = await api.simulation(corps, signal);
      app.simulation.accepte = historique;
    } else {
      app.etat = await api.etat(t, signal);
    }
    app.transits = app.couches.transits ? await api.transits(t, signal) : null;
    if (app.mode === 'comparaison' && app.comparaison.scenarioId !== null) {
      const resultat = await api.comparaisonScenario(app.comparaison.scenarioId, t, signal);
      app.comparaison.diff = resultat.diff;
      app.comparaison.etat2 = resultat.etat;
      app.comparaison.scenario = resultat.scenario;
    } else if (app.mode === 'comparaison' && app.comparaison.instant2) {
      const t2 = app.comparaison.instant2;
      const [diff, etat2] = await Promise.all([api.diff(t, t2, signal), api.etat(t2, signal)]);
      app.comparaison.diff = diff;
      app.comparaison.etat2 = etat2;
    }
    await chargerEvenementsSiBesoin(t, signal);
    void chargerSysteme(t, signal);
    await chargerContraintesSiBesoin(t);
    if (signal.aborted) return;
    app.erreur = null;
  } catch (erreur) {
    if (signal.aborted) return;
    if (simulation && erreur instanceof ErreurApi && erreur.statut === 422) {
      refuserScenario(erreur.message);
    } else if (
      app.comparaison.scenarioId !== null &&
      erreur instanceof ErreurApi &&
      erreur.statut === 404
    ) {
      comparerAvecInstant();
      void chargerScenarios();
      app.erreur = "Cette simulation n'existe plus (supprimée par un autre utilisateur ?).";
    } else {
      app.erreur = messageErreur(erreur);
    }
  } finally {
    if (!signal.aborted) app.chargement = false;
  }
}

/** Charge les événements (repères de la frise) pour l'année de l'instant affiché. */
async function chargerEvenementsSiBesoin(t: string, signal: AbortSignal): Promise<void> {
  const annee = Number(t.slice(0, 4));
  const debut = `${annee}-01-01T00:00`;
  const fin = `${annee + 1}-01-01T00:00`;
  const fenetre = app.fenetreEvenements;
  if (fenetre?.debut === debut && fenetre.fin === fin) return;
  const evenements = await api.evenements(debut, fin, signal);
  if (signal.aborted) return;
  app.evenements = evenements;
  app.fenetreEvenements = { debut, fin };
}

/** Charge les fenêtres annuelles en intervalles API de 28 jours, sans relancer sur chaque heure. */
async function chargerContraintesSiBesoin(t: string): Promise<void> {
  const annee = Number(t.slice(0, 4));
  const debutAnnee = `${annee}-01-01T00:00`;
  const finAnnee = `${annee + 1}-01-01T00:00`;
  const fenetre = app.fenetreContraintes;
  if (fenetre?.debut === debutAnnee && fenetre.fin === finAnnee) return;
  if (
    chargementFenetreContraintes?.debut === debutAnnee &&
    chargementFenetreContraintes.fin === finAnnee
  ) {
    return chargementFenetreContraintes.promesse;
  }

  const intervalles: { debut: string; fin: string }[] = [];
  let debut = debutAnnee;
  while (debut < finAnnee) {
    const prochain = decaler(debut, 24 * 28);
    const fin = prochain < finAnnee ? prochain : finAnnee;
    intervalles.push({ debut, fin });
    debut = fin;
  }
  controleurFenetreContraintes?.abort();
  const controleurChargement = new AbortController();
  controleurFenetreContraintes = controleurChargement;
  app.fenetresContraintes = [];
  const promesse = (async () => {
    try {
      const resultats = await Promise.all(
        intervalles.map(({ debut, fin }) =>
          api.fenetresContraintes(debut, fin, controleurChargement.signal),
        ),
      );
      if (controleurChargement.signal.aborted) return;

      const fenetres = resultats
        .flat()
        .sort(
          (a, b) =>
            a.contrainte.id.localeCompare(b.contrainte.id) ||
            a.debut.localeCompare(b.debut) ||
            a.fin.localeCompare(b.fin),
        );
      const fusionnees: FenetreContrainte[] = [];
      for (const actuelle of fenetres) {
        const precedente = fusionnees.at(-1);
        if (
          precedente?.contrainte.id === actuelle.contrainte.id &&
          precedente.contrainte.gravite === actuelle.contrainte.gravite &&
          precedente.contrainte.message === actuelle.contrainte.message &&
          precedente.fin.slice(0, 16) === actuelle.debut.slice(0, 16)
        ) {
          fusionnees[fusionnees.length - 1] = { ...precedente, fin: actuelle.fin };
        } else {
          fusionnees.push(actuelle);
        }
      }
      fusionnees.sort((a, b) => a.debut.localeCompare(b.debut) || a.fin.localeCompare(b.fin));
      app.fenetresContraintes = fusionnees;
      app.fenetreContraintes = { debut: debutAnnee, fin: finAnnee };
    } catch (erreur) {
      if (!controleurChargement.signal.aborted) throw erreur;
    }
  })();
  const chargement = { debut: debutAnnee, fin: finAnnee, promesse };
  chargementFenetreContraintes = chargement;
  try {
    await promesse;
  } finally {
    if (chargementFenetreContraintes === chargement) chargementFenetreContraintes = null;
  }
}

/** Oublie les événements chargés (après un import, par exemple). */
export function invaliderEvenements(): void {
  app.fenetreEvenements = null;
  controleurFenetreContraintes?.abort();
  controleurFenetreContraintes = null;
  chargementFenetreContraintes = null;
  app.fenetreContraintes = null;
  app.fenetresContraintes = [];
  planifierRafraichissement();
}

/** Déplace l'instant observé d'un nombre d'heures. */
export function deplacer(heures: number): void {
  app.instant = decaler(app.instant, heures);
}

/**
 * Montre un ouvrage cité dans un panneau : la carte principale s'y recentre et sa fenêtre
 * de détail s'ouvre à la position d'écran donnée (le centre de la carte, en principe).
 */
export function montrerSurCarte(type: 'ligne' | 'poste', id: string, x: number, y: number): void {
  app.selection = { type, id, x, y };
  app.focusCarte = { type, id, numero: (app.focusCarte?.numero ?? 0) + 1 };
}

/** Revient à « maintenant ». */
export function revenirAMaintenant(): void {
  if (app.config) app.instant = heurePleine(app.config.maintenant);
}

// --- Simulation interactive -------------------------------------------------------------------

/** Scénario de simulation en cours. */
export function scenarioCourant(): Scenario {
  return app.simulation.historique.present;
}

/** Remplace l'historique du scénario et met à jour le réseau dessiné. */
function definirHistorique(historique: Historique<Scenario>): void {
  app.simulation.historique = historique;
  app.reseau = reseauAffiche();
}

function reseauAffiche(): Reseau | null {
  if (!app.reseauBase || app.mode !== 'simulation') return app.reseauBase;
  return etendreReseau(app.reseauBase, scenarioCourant());
}

/** Applique une transition si elle respecte les règles (pré-contrôle local). */
function transition(suivant: Historique<Scenario>): boolean {
  if (!app.reseauBase || !app.config) return false;
  const refus = refusIsolement(
    app.reseauBase,
    app.config,
    app.etat,
    scenarioCourant(),
    suivant.present,
  );
  app.simulation.message = refus;
  if (refus) return false;
  definirHistorique(suivant);
  return true;
}

/** Nouvelle action de simulation (annulable). */
function agir(suivant: Scenario): boolean {
  return transition(enregistrer(app.simulation.historique, suivant));
}

/** Le serveur a refusé le scénario : retour au dernier scénario accepté. */
function refuserScenario(message: string): void {
  const accepte = app.simulation.accepte;
  const identique =
    JSON.stringify($state.snapshot(accepte.present)) ===
    JSON.stringify($state.snapshot(scenarioCourant()));
  // Un scénario déjà accepté peut devenir invalide à un autre instant : on repart de zéro.
  definirHistorique(identique ? nouvelHistorique(scenarioVide()) : accepte);
  app.simulation.accepte = app.simulation.historique;
  app.simulation.message = message;
}

export function annulerSimulation(): void {
  transition(annuler(app.simulation.historique));
}

export function retablirSimulation(): void {
  transition(retablir(app.simulation.historique));
}

/** Vide le scénario (action elle-même annulable). */
export function reinitialiserSimulation(): void {
  agir(scenarioVide());
}

export function choisirOutil(outil: OutilCarte): void {
  app.simulation.outil = outil;
  if (outil === 'catastrophe' && !typeCatastropheChoisi()) {
    const premier = app.config?.regles_simulation.catastrophes[0];
    if (premier) choisirTypeCatastrophe(premier.id);
  }
  app.simulation.posteEnAttente = null;
  app.simulation.recherche = '';
  app.selection = null;
}

export function effacerMessageSimulation(): void {
  app.simulation.message = null;
}

/**
 * Coupe une ligne en service, remet en service une ligne réellement hors service, rend son
 * état réel à une ligne déjà simulée, ou retire une ligne ajoutée.
 */
export function basculerLigneSimulee(ligneId: string): void {
  if (!app.etat || app.etat.instant.slice(0, 16) !== app.instant) {
    app.simulation.message = 'Situation en cours de calcul : réessayez dans un instant.';
    return;
  }
  if (lignesSinistrees(scenarioCourant()).includes(ligneId)) {
    app.simulation.message =
      'Ligne mise hors service par une catastrophe : retirez la catastrophe.';
    return;
  }
  const etat = app.etat.lignes.find((l) => l.ligne_id === ligneId);
  if (!etat) {
    app.simulation.message =
      'Aucun état connu à cette date : choisissez une date couverte par les données.';
    return;
  }
  agir(basculerLigne(scenarioCourant(), ligneId, etat.en_service));
}

/**
 * Outil « hors tension » : coupe toutes les lignes en service du poste, ou le remet sous
 * tension s'il l'est déjà par le scénario. Une seule action, donc un seul « annuler ».
 */
export function basculerPosteHorsTension(posteId: string): void {
  if (!app.etat || app.etat.instant.slice(0, 16) !== app.instant) {
    app.simulation.message = 'Situation en cours de calcul : réessayez dans un instant.';
    return;
  }
  const etat = app.etat;
  const enService = (id: string) => etat.lignes.find((l) => l.ligne_id === id)?.en_service ?? false;
  const lignes = app.reseau?.lignes ?? [];
  const actuel = scenarioCourant();
  const suivant = mettrePosteHorsTension(actuel, posteId, lignes, enService);
  if (JSON.stringify(suivant) === JSON.stringify(actuel)) {
    app.simulation.message = 'Ce poste n’a aucune ligne en service à couper.';
    return;
  }
  agir(suivant);
}

/** Type de catastrophe actuellement choisi dans la barre d'outils. */
export function typeCatastropheChoisi(): TypeCatastrophe | undefined {
  return app.config?.regles_simulation.catastrophes.find(
    (c) => c.id === app.simulation.catastrophe.type,
  );
}

/** Choisit un type de catastrophe et reprend son rayon par défaut. */
export function choisirTypeCatastrophe(id: string): void {
  const type = app.config?.regles_simulation.catastrophes.find((c) => c.id === id);
  if (!type) return;
  app.simulation.catastrophe = { type: id, rayonKm: type.rayon_km_defaut };
}

/**
 * Pose la catastrophe choisie au point cliqué (coordonnées du schéma). Les postes de la zone
 * et les lignes qui la traversent, selon le type, sont mis hors service : une seule action,
 * annulable. Sans ouvrage touché, rien n'est posé.
 */
export function placerCatastrophe(x: number, y: number): void {
  const type = typeCatastropheChoisi();
  if (!type || !app.reseauBase) return;
  const rayonKm = app.simulation.catastrophe.rayonKm;
  const impact = evaluerImpact(app.reseauBase, type, { x, y }, rayonKm);
  if (!impact.lignes.length && !impact.postes.length) {
    app.simulation.message = type.bande_littorale_km
      ? 'Aucun ouvrage proche du rivage dans cette zone.'
      : 'Aucun ouvrage dans cette zone.';
    return;
  }
  agir(
    ajouterCatastrophe(scenarioCourant(), {
      type: type.id,
      x,
      y,
      rayon_km: rayonKm,
      postes: impact.postes,
      lignes: impact.lignes,
    }),
  );
}

/** Retire une catastrophe : ses ouvrages retrouvent leur état. */
export function retirerCatastropheSimulee(catastropheId: string): void {
  agir(retirerCatastrophe(scenarioCourant(), catastropheId));
}

/** Retire un ouvrage ajouté (poste et ses lignes). */
export function retirerPosteSimule(posteId: string): void {
  agir(retirerPoste(scenarioCourant(), posteId));
}

/** Mode « ajouter une ligne » : premier clic = départ, second clic = arrivée. */
export function choisirExtremite(posteId: string): void {
  const depart = app.simulation.posteEnAttente;
  if (!depart || !app.config) {
    app.simulation.posteEnAttente = posteId;
    return;
  }
  app.simulation.posteEnAttente = null;
  if (depart !== posteId) {
    app.simulation.formulaireLigne = { posteA: depart, posteB: posteId, ligneId: null };
  }
}

/** Ouvre le formulaire pour changer la tension ou le type d'une ligne ajoutée. */
export function modifierLigneSimulee(ligneId: string): void {
  const ligne = scenarioCourant().lignesAjoutees.find((l) => l.id === ligneId);
  if (ligne) {
    app.simulation.formulaireLigne = { posteA: ligne.poste_a, posteB: ligne.poste_b, ligneId };
  }
}

export function fermerFormulaireLigne(): void {
  app.simulation.formulaireLigne = null;
}

/** Valide le formulaire de ligne : crée la ligne, ou modifie celle en cours d'édition. */
export function validerFormulaireLigne(details: DetailsLigne): void {
  const formulaire = app.simulation.formulaireLigne;
  if (!formulaire) return;
  const suivant = formulaire.ligneId
    ? modifierLigne(scenarioCourant(), formulaire.ligneId, details)
    : ajouterLigne(scenarioCourant(), formulaire.posteA, formulaire.posteB, details);
  if (agir(suivant)) app.simulation.formulaireLigne = null;
}

/** Mode « ajouter un poste » : crée un poste sur l'emplacement cliqué. */
/** Mode « ajouter un poste » : ouvre le formulaire de pose sur l'emplacement choisi. */
export function ajouterPosteSurEmplacement(emplacementId: string): void {
  if (app.reseauBase?.emplacements.some((e) => e.id === emplacementId)) {
    app.simulation.formulairePoste = { emplacementId, posteId: null };
  }
}

/** Ouvre le formulaire pour modifier les informations d'un poste ajouté. */
export function modifierPosteSimule(posteId: string): void {
  const poste = scenarioCourant().postesAjoutes.find((p) => p.id === posteId);
  if (poste) app.simulation.formulairePoste = { emplacementId: poste.emplacement_id, posteId };
}

export function fermerFormulairePoste(): void {
  app.simulation.formulairePoste = null;
}

/** Valide le formulaire : crée le poste, ou modifie celui en cours d'édition (annulable). */
export function validerFormulairePoste(details: DetailsPoste): void {
  const formulaire = app.simulation.formulairePoste;
  const emplacement = app.reseauBase?.emplacements.find((e) => e.id === formulaire?.emplacementId);
  if (!formulaire || !emplacement) return;
  const suivant = formulaire.posteId
    ? modifierPoste(scenarioCourant(), formulaire.posteId, details)
    : ajouterPoste(scenarioCourant(), emplacement, details);
  if (agir(suivant)) {
    app.simulation.formulairePoste = null;
    app.simulation.recherche = '';
  }
}

/** Change de mode (la fenêtre de détail ouverte est refermée). */
export function changerMode(mode: Mode): void {
  if (mode === 'simulation' && accesLocal.horsConnexion) return;
  app.mode = mode;
  app.selection = null;
  app.simulation.posteEnAttente = null;
  app.reseau = reseauAffiche();
}

/** Oublie le chemin de réalimentation affiché. */
export function effacerRealimentation(): void {
  controleurRealimentation?.abort();
  Object.assign(app.realimentation, {
    posteId: null,
    resultat: null,
    choix: 0,
    chargement: false,
    erreur: null,
  });
}

let controleurRealimentation: AbortController | null = null;

/**
 * Cherche comment réalimenter un poste dans la situation affichée (réelle, ou simulée si
 * un scénario est en cours). Le résultat remplace le précédent ; rien n'est enregistré.
 */
export async function chercherRealimentation(posteId: string): Promise<void> {
  if (accesLocal.horsConnexion) return;
  effacerRealimentation();
  controleurRealimentation = new AbortController();
  const { signal } = controleurRealimentation;
  Object.assign(app.realimentation, { posteId, chargement: true });
  try {
    // Hors simulation, la situation de départ est la situation réelle (scénario vide).
    const scenario = app.mode === 'simulation' ? scenarioCourant() : scenarioVide();
    const resultat = await api.realimentation(
      { ...requeteSimulation($state.snapshot(scenario), app.instant), poste_id: posteId },
      signal,
    );
    if (!signal.aborted) app.realimentation.resultat = resultat;
  } catch (erreur) {
    if (!signal.aborted) app.realimentation.erreur = messageErreur(erreur);
  } finally {
    if (!signal.aborted) app.realimentation.chargement = false;
  }
}

/**
 * Applique les manœuvres d'une proposition au scénario de simulation (action annulable) :
 * chaque ligne à fermer est remise en service, ou retrouve son état réel si le scénario
 * l'avait coupée.
 */
export function appliquerProposition(proposition: { lignes_a_fermer: string[] }): void {
  const depart = app.mode === 'simulation' ? scenarioCourant() : scenarioVide();
  const suivant = {
    ...depart,
    horsService: depart.horsService.filter((l) => !proposition.lignes_a_fermer.includes(l)),
    enService: [
      ...depart.enService,
      ...proposition.lignes_a_fermer.filter(
        (l) => !depart.horsService.includes(l) && !depart.enService.includes(l),
      ),
    ],
  };
  if (app.mode !== 'simulation') changerMode('simulation');
  agir(suivant);
}

// --- Simulations sauvegardées ------------------------------------------------------------------

/** Recharge la liste des simulations sauvegardées. */
export async function chargerScenarios(): Promise<void> {
  try {
    app.scenarios = await api.scenarios();
  } catch (erreur) {
    app.erreur = messageErreur(erreur);
  }
}

/**
 * Sauvegarde la simulation en cours (instant affiché + actions). Le serveur la refuse si elle
 * n'est plus valide (422) : l'erreur est relayée à l'appelant.
 */
export async function sauvegarderSimulation(nom: string): Promise<ScenarioSauvegarde> {
  const contenu = contenuScenario($state.snapshot(scenarioCourant()));
  const scenario = await api.sauvegarderScenario(nom, app.instant, contenu);
  await chargerScenarios();
  return scenario;
}

export async function supprimerScenarioSauvegarde(id: number): Promise<void> {
  await api.supprimerScenario(id);
  if (app.comparaison.scenarioId === id) comparerAvecInstant();
  await chargerScenarios();
}

/** Ouvre la comparaison : situation réelle (instant de la frise) ↔ simulation sauvegardée. */
export function comparerAvecScenario(id: number): void {
  app.comparaison.scenarioId = id;
  app.comparaison.scenario = app.scenarios.find((s) => s.id === id) ?? null;
  app.comparaison.diff = null;
  app.comparaison.etat2 = null;
  app.comparaison.vue = 'cote-a-cote';
  if (app.mode !== 'comparaison') changerMode('comparaison');
}

/** Revient à la comparaison entre deux instants. */
export function comparerAvecInstant(): void {
  app.comparaison.scenarioId = null;
  app.comparaison.scenario = null;
  app.comparaison.diff = null;
  app.comparaison.etat2 = null;
}

// --- Open data EDF Corse ------------------------------------------------------------------------

/** Système électrique à l'instant : sans effet bloquant (données facultatives). */
async function chargerSysteme(t: string, signal: AbortSignal): Promise<void> {
  try {
    const systeme = await api.systeme(t, signal);
    if (app.instant === t) app.systeme = systeme;
  } catch {
    if (!signal.aborted) app.systeme = null;
  }
}

/** Charge une couche open data la première fois qu'elle est affichée. */
export async function chargerCoucheOpenData(couche: 'production' | 'hta'): Promise<void> {
  if (app.opendata[couche] !== null) return;
  try {
    if (couche === 'production') app.opendata.production = await api.productionInstallee();
    else app.opendata.hta = await api.reseauHta();
  } catch (erreur) {
    app.erreur = messageErreur(erreur);
  }
}
