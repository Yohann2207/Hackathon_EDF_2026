/**
 * État global de l'interface (runes Svelte 5) et actions qui le modifient.
 *
 * Les composants lisent `app` et appellent les fonctions exportées ; les appels à l'API
 * sont regroupés ici. Une requête en cours est annulée dès qu'une plus récente part
 * (déplacement rapide sur la frise), pour n'afficher que la dernière réponse.
 */

import { api, messageErreur } from './api';
import { decaler, heurePleine } from './temps';
import type {
  ConfigPublique,
  DiffReseau,
  EtatReseau,
  PeriodeEtat,
  Realimentation,
  Reseau,
  TransitsReseau,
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
/** Fenêtre de chargement des événements autour de l'instant affiché (la frise). */
const FENETRE_EVENEMENTS_JOURS = 180;

export const app = $state({
  config: null as ConfigPublique | null,
  reseau: null as Reseau | null,
  /** Instant observé (« AAAA-MM-JJTHH:MM »). */
  instant: '',
  etat: null as EtatReseau | null,
  transits: null as TransitsReseau | null,
  evenements: [] as PeriodeEtat[],
  fenetreEvenements: null as { debut: string; fin: string } | null,
  couches: {} as Record<string, boolean>,
  mode: 'exploration' as Mode,
  selection: null as Selection | null,
  posteDetaille: null as string | null,
  comparaison: {
    instant2: '',
    vue: 'superposee' as VueComparaison,
    diff: null as DiffReseau | null,
    etat2: null as EtatReseau | null,
  },
  simulation: {
    horsService: [] as string[],
    enService: [] as string[],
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
export async function initialiser(): Promise<void> {
  try {
    const [config, reseau] = await Promise.all([api.config(), api.reseau()]);
    app.config = config;
    app.reseau = reseau;
    app.couches = Object.fromEntries(config.couches.map((c) => [c.id, c.visible_par_defaut]));
    const maintenant = heurePleine(config.maintenant);
    const historique = config.couverture_reference?.historique?.at(-1);
    const previsionnel = config.couverture_reference?.previsionnel?.[0];
    app.instant = dateCouverte(maintenant, config)
      ? maintenant
      : historique
        ? decaler(historique.fin, -1)
        : (previsionnel?.debut.slice(0, 16) ?? maintenant);
    const lendemain = decaler(app.instant, 24);
    app.comparaison.instant2 = dateCouverte(lendemain, config)
      ? lendemain
      : (previsionnel?.debut.slice(0, 16) ?? app.instant);
  } catch (erreur) {
    app.erreur = messageErreur(erreur);
  }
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
  try {
    app.etat =
      app.mode === 'simulation' && dateCouverte(t, app.config)
        ? await api.simulation(
            {
              instant: t,
              lignes_hors_service: [...app.simulation.horsService],
              lignes_en_service: [...app.simulation.enService],
            },
            signal,
          )
        : await api.etat(t, signal);
    app.transits = app.couches.transits ? await api.transits(t, signal) : null;
    if (app.mode === 'comparaison' && app.comparaison.instant2) {
      const t2 = app.comparaison.instant2;
      const [diff, etat2] = await Promise.all([api.diff(t, t2, signal), api.etat(t2, signal)]);
      app.comparaison.diff = diff;
      app.comparaison.etat2 = etat2;
    }
    await chargerEvenementsSiBesoin(t);
    app.erreur = null;
  } catch (erreur) {
    if (!signal.aborted) app.erreur = messageErreur(erreur);
  } finally {
    if (!signal.aborted) app.chargement = false;
  }
}

/** Charge les événements (repères de la frise) si l'instant sort de la fenêtre déjà chargée. */
async function chargerEvenementsSiBesoin(t: string): Promise<void> {
  const fenetre = app.fenetreEvenements;
  if (fenetre && t >= fenetre.debut && t <= fenetre.fin) return;
  const debut = decaler(t, -24 * FENETRE_EVENEMENTS_JOURS);
  const fin = decaler(t, 24 * FENETRE_EVENEMENTS_JOURS);
  app.evenements = await api.evenements(debut, fin);
  app.fenetreEvenements = { debut, fin };
}

/** Oublie les événements chargés (après un import, par exemple). */
export function invaliderEvenements(): void {
  app.fenetreEvenements = null;
  planifierRafraichissement();
}

/** Déplace l'instant observé d'un nombre d'heures. */
export function deplacer(heures: number): void {
  app.instant = decaler(app.instant, heures);
}

/** Revient à « maintenant ». */
export function revenirAMaintenant(): void {
  if (app.config) app.instant = heurePleine(app.config.maintenant);
}

/**
 * Simulation : bascule une ligne. Une ligne en service est mise hors service ; une ligne
 * réellement hors service est remise en service ; une ligne déjà simulée retrouve son état réel.
 */
export function basculerLigneSimulee(ligneId: string): void {
  const { horsService, enService } = app.simulation;
  for (const liste of [horsService, enService]) {
    const position = liste.indexOf(ligneId);
    if (position >= 0) {
      liste.splice(position, 1);
      return;
    }
  }
  const etat = app.etat?.lignes.find((l) => l.ligne_id === ligneId);
  if (etat && app.etat?.instant.slice(0, 16) === app.instant) {
    (etat.en_service ? horsService : enService).push(ligneId);
  }
}

/** Vide le scénario de simulation. */
export function reinitialiserSimulation(): void {
  app.simulation.horsService.splice(0);
  app.simulation.enService.splice(0);
}

/** Change de mode (la fenêtre de détail ouverte est refermée). */
export function changerMode(mode: Mode): void {
  app.mode = mode;
  app.selection = null;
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
  effacerRealimentation();
  controleurRealimentation = new AbortController();
  const { signal } = controleurRealimentation;
  Object.assign(app.realimentation, { posteId, chargement: true });
  try {
    const resultat = await api.realimentation(
      {
        poste_id: posteId,
        instant: app.instant,
        lignes_hors_service: app.mode === 'simulation' ? [...app.simulation.horsService] : [],
        lignes_en_service: app.mode === 'simulation' ? [...app.simulation.enService] : [],
      },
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
 * Applique les manœuvres d'une proposition au scénario de simulation : chaque ligne à fermer
 * est remise en service (ou retirée de la liste des lignes simulées hors service).
 */
export function appliquerProposition(proposition: { lignes_a_fermer: string[] }): void {
  if (app.mode !== 'simulation') {
    reinitialiserSimulation(); // le chemin a été calculé sur la situation réelle
    changerMode('simulation');
  }
  const { horsService, enService } = app.simulation;
  for (const ligne of proposition.lignes_a_fermer) {
    const position = horsService.indexOf(ligne);
    if (position >= 0) horsService.splice(position, 1);
    else if (!enService.includes(ligne)) enService.push(ligne);
  }
}
