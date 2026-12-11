/**
 * Client de l'API REST (préfixe /api). Chaque fonction renvoie des données typées ;
 * une réponse d'erreur devient une ErreurApi, avec le détail renvoyé par le serveur.
 */

import { accesLocal, copieEnMemoire } from './accesLocal.svelte';
import {
  diffLocal,
  etatLocal,
  evenementsLocaux,
  schemaLocal,
  transitsLocaux,
  visuelLocal,
} from './consultationLocale';
import type {
  Carte3D,
  ProductionCommune,
  ReseauHta,
  SystemeElectrique,
  ComparaisonScenario,
  ContenuScenario,
  ScenarioSauvegarde,
  ConfigPublique,
  CopieHorsConnexion,
  DiffReseau,
  DonneesVisualisation,
  EtatReseau,
  FenetreContrainte,
  PeriodeEtat,
  PlanTravaux,
  RapportImport,
  Realimentation,
  Reseau,
  SchemaPoste,
  TransitsReseau,
  TypeImport,
} from './types';

const BASE = '/api';

export class ErreurConnexion extends Error {
  constructor() {
    super('Serveur inaccessible. Vérifiez la connexion ou le lancement du serveur local.');
  }
}

/** Erreur renvoyée par l'API (message lisible et, pour un import refusé, détails ligne par ligne). */
export class ErreurApi extends Error {
  readonly statut: number;
  readonly details: string[];

  constructor(message: string, statut: number, details: string[] = []) {
    super(message);
    this.statut = statut;
    this.details = details;
  }
}

async function lire<T>(reponse: Response): Promise<T> {
  if (reponse.ok) {
    return (await reponse.json()) as T;
  }
  let message = `Erreur ${reponse.status}`;
  let details: string[] = [];
  try {
    const corps = await reponse.json();
    message = typeof corps.detail === 'string' ? corps.detail : JSON.stringify(corps.detail);
    details = Array.isArray(corps.erreurs) ? corps.erreurs : [];
  } catch {
    // Corps non JSON : on garde le message générique.
  }
  throw new ErreurApi(message, reponse.status, details);
}

function url(chemin: string, parametres: Record<string, string | undefined> = {}): string {
  const requete = new URLSearchParams();
  for (const [cle, valeur] of Object.entries(parametres)) {
    if (valeur !== undefined) requete.set(cle, valeur);
  }
  const suite = requete.toString();
  return `${BASE}${chemin}${suite ? `?${suite}` : ''}`;
}

async function demander(adresse: string, options?: RequestInit): Promise<Response> {
  let reponse: Response;
  try {
    reponse = await fetch(adresse, { ...options, cache: 'no-store' });
  } catch (erreur) {
    const delaiDepasse = erreur instanceof DOMException && erreur.name === 'TimeoutError';
    if (!delaiDepasse && (options?.signal?.aborted || !(erreur instanceof TypeError))) throw erreur;
    accesLocal.horsConnexion = true;
    throw new ErreurConnexion();
  }
  accesLocal.horsConnexion = [502, 503, 504].includes(reponse.status);
  if (accesLocal.horsConnexion) throw new ErreurConnexion();
  return reponse;
}

async function obtenir<T>(
  chemin: string,
  parametres: Record<string, string | undefined> = {},
  signal?: AbortSignal,
  lireCopie?: (copie: CopieHorsConnexion) => T,
): Promise<T> {
  const copie = copieEnMemoire();
  if (accesLocal.horsConnexion && copie && lireCopie) {
    signal?.throwIfAborted();
    return lireCopie(copie);
  }
  try {
    return await lire<T>(await demander(url(chemin, parametres), { signal }));
  } catch (erreur) {
    const copie = copieEnMemoire();
    if (erreur instanceof ErreurConnexion && copie && lireCopie) return lireCopie(copie);
    throw erreur;
  }
}

export interface RequeteSimulation extends ContenuScenario {
  instant: string;
}

export interface EtatAuthentification {
  authentifie: boolean;
}

export interface RequeteRealimentation extends RequeteSimulation {
  poste_id: string;
}

const TYPE_WORD = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';

/** Récupère un document Word produit par le serveur. */
async function telechargerWord(adresse: string): Promise<Blob> {
  const reponse = await fetch(adresse);
  if (!reponse.ok) await lire<never>(reponse);
  if (reponse.headers.get('Content-Type')?.split(';')[0] !== TYPE_WORD) {
    throw new Error('Le serveur n’a pas renvoyé un document Word.');
  }
  return reponse.blob();
}

export const api = {
  session: () => obtenir<EtatAuthentification>('/auth/session', {}, AbortSignal.timeout(6000)),
  connecter: (username: string, motDePasse: string) =>
    demander(url('/auth/login'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, mot_de_passe: motDePasse }),
    }).then((r) => lire<EtatAuthentification>(r)),
  deconnecter: () =>
    demander(url('/auth/logout'), { method: 'POST' }).then((r) => lire<EtatAuthentification>(r)),
  copieHorsConnexion: () => obtenir<CopieHorsConnexion>('/hors-connexion'),
  config: () => obtenir<ConfigPublique>('/config', {}, undefined, (copie) => copie.config),
  reseau: () => obtenir<Reseau>('/reseau', {}, undefined, (copie) => copie.reseau),
  etat: (t: string, signal?: AbortSignal) =>
    obtenir<EtatReseau>('/etat', { t }, signal, (copie) => etatLocal(copie, t)),
  diff: (t1: string, t2: string, signal?: AbortSignal) =>
    obtenir<DiffReseau>('/diff', { t1, t2 }, signal, (copie) => diffLocal(copie, t1, t2)),
  transits: (t: string, signal?: AbortSignal) =>
    obtenir<TransitsReseau>('/transits', { t }, signal, (copie) => transitsLocaux(copie, t)),
  evenements: (debut: string, fin: string, signal?: AbortSignal) =>
    obtenir<PeriodeEtat[]>('/evenements', { debut, fin }, signal, (copie) =>
      evenementsLocaux(copie, debut, fin),
    ),
  fenetresContraintes: (debut: string, fin: string, signal?: AbortSignal) =>
    obtenir<FenetreContrainte[]>('/contraintes/fenetres', { debut, fin }, signal),
  visualisation: (debut: string, fin: string, signal?: AbortSignal) =>
    obtenir<DonneesVisualisation>('/visualisation', { debut, fin }, signal, (copie) =>
      visuelLocal(copie, debut, fin),
    ),
  schemaPoste: (posteId: string, t: string) =>
    obtenir<SchemaPoste>(
      `/postes/${encodeURIComponent(posteId)}/schema`,
      { t },
      undefined,
      (copie) => schemaLocal(copie, posteId, t),
    ),

  simulation: (corps: RequeteSimulation, signal?: AbortSignal) =>
    demander(url('/simulation'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corps),
      signal,
    }).then((r) => lire<EtatReseau>(r)),

  realimentation: (corps: RequeteRealimentation, signal?: AbortSignal) =>
    demander(url('/realimentation'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corps),
      signal,
    }).then((r) => lire<Realimentation>(r)),

  carte3d: (t: string, scenario?: number | null) =>
    obtenir<Carte3D>('/carte3d', { t, scenario: scenario ? String(scenario) : undefined }),
  planification: (
    corps: { lignes: string[]; duree_jours: number; debut: string; fin: string },
    signal?: AbortSignal,
  ) =>
    demander(url('/planification'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corps),
      signal,
    }).then((r) => lire<PlanTravaux>(r)),

  systeme: (t: string, signal?: AbortSignal) =>
    obtenir<SystemeElectrique>('/systeme', { t }, signal),
  productionInstallee: () => obtenir<ProductionCommune[]>('/opendata/production-installee'),
  reseauHta: () => obtenir<ReseauHta>('/opendata/reseau-hta'),

  scenarios: () => obtenir<ScenarioSauvegarde[]>('/scenarios'),
  sauvegarderScenario: (nom: string, instant: string, scenario: ContenuScenario) =>
    fetch(url('/scenarios'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ nom, instant, scenario }),
    }).then((r) => lire<ScenarioSauvegarde>(r)),
  supprimerScenario: async (id: number): Promise<void> => {
    const reponse = await fetch(url(`/scenarios/${id}`), { method: 'DELETE' });
    if (!reponse.ok) await lire<never>(reponse);
  },
  comparaisonScenario: (id: number, t: string, signal?: AbortSignal) =>
    obtenir<ComparaisonScenario>(`/scenarios/${id}/comparaison`, { t }, signal),

  importer: (type: TypeImport, fichier: File, jeton?: string) => {
    const donnees = new FormData();
    donnees.append('fichier', fichier);
    return demander(url(`/import/${type}`), {
      method: 'POST',
      body: donnees,
      headers: jeton ? { 'X-Jeton-Import': jeton } : {},
    }).then((r) => lire<RapportImport>(r));
  },

  /** Adresse d'un export produit par le serveur (image du schéma ou rapport Word). */
  urlExport: (format: 'svg' | 'png' | 'pdf', t: string) => url(`/export/${format}`, { t }),
  rapportWord: async (jour: string, heure: string): Promise<Blob> => {
    const reponse = await demander(url('/export/docx', { jour, heure }));
    if (!reponse.ok) await lire<never>(reponse);
    if (
      reponse.headers.get('Content-Type')?.split(';')[0] !==
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    ) {
      throw new Error('Le serveur n’a pas renvoyé un document Word.');
    }
    return reponse.blob();
  },
  /** Résumé Word de la comparaison de deux instants. */
  rapportComparaison: (t1: string, t2: string): Promise<Blob> =>
    telechargerWord(url('/export/comparaison', { t1, t2 })),
};

/** Message lisible pour n'importe quelle erreur. */
export function messageErreur(erreur: unknown): string {
  if (erreur instanceof ErreurApi) return erreur.message;
  if (erreur instanceof TypeError) return "Impossible de joindre l'API : est-elle démarrée ?";
  return erreur instanceof Error ? erreur.message : String(erreur);
}
