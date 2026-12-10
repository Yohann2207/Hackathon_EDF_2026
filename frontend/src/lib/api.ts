/**
 * Client de l'API REST (préfixe /api). Chaque fonction renvoie des données typées ;
 * une réponse d'erreur devient une ErreurApi, avec le détail renvoyé par le serveur.
 */

import type {
  ConfigPublique,
  DiffReseau,
  DonneesVisualisation,
  EtatReseau,
  LigneAjoutee,
  PeriodeEtat,
  PosteAjoute,
  RapportImport,
  Realimentation,
  Reseau,
  SchemaPoste,
  TransitsReseau,
  TypeImport,
} from './types';

const BASE = '/api';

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

function obtenir<T>(
  chemin: string,
  parametres: Record<string, string | undefined> = {},
  signal?: AbortSignal,
): Promise<T> {
  return fetch(url(chemin, parametres), { signal }).then((r) => lire<T>(r));
}

export interface RequeteSimulation {
  instant: string;
  lignes_hors_service: string[];
  lignes_en_service: string[];
  /** Lignes mises hors service par une catastrophe (échappent à la règle des sources). */
  lignes_sinistrees: string[];
  postes_ajoutes: PosteAjoute[];
  lignes_ajoutees: LigneAjoutee[];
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
  session: () => obtenir<EtatAuthentification>('/auth/session'),
  connecter: (username: string, motDePasse: string) =>
    fetch(url('/auth/login'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, mot_de_passe: motDePasse }),
    }).then((r) => lire<EtatAuthentification>(r)),
  deconnecter: () =>
    fetch(url('/auth/logout'), { method: 'POST' }).then((r) => lire<EtatAuthentification>(r)),
  config: () => obtenir<ConfigPublique>('/config'),
  reseau: () => obtenir<Reseau>('/reseau'),
  etat: (t: string, signal?: AbortSignal) => obtenir<EtatReseau>('/etat', { t }, signal),
  diff: (t1: string, t2: string, signal?: AbortSignal) =>
    obtenir<DiffReseau>('/diff', { t1, t2 }, signal),
  transits: (t: string, signal?: AbortSignal) =>
    obtenir<TransitsReseau>('/transits', { t }, signal),
  evenements: (debut: string, fin: string, signal?: AbortSignal) =>
    obtenir<PeriodeEtat[]>('/evenements', { debut, fin }, signal),
  visualisation: (debut: string, fin: string, signal?: AbortSignal) =>
    obtenir<DonneesVisualisation>('/visualisation', { debut, fin }, signal),
  schemaPoste: (posteId: string, t: string) =>
    obtenir<SchemaPoste>(`/postes/${encodeURIComponent(posteId)}/schema`, { t }),

  simulation: (corps: RequeteSimulation, signal?: AbortSignal) =>
    fetch(url('/simulation'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corps),
      signal,
    }).then((r) => lire<EtatReseau>(r)),

  realimentation: (corps: RequeteRealimentation, signal?: AbortSignal) =>
    fetch(url('/realimentation'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corps),
      signal,
    }).then((r) => lire<Realimentation>(r)),

  importer: (type: TypeImport, fichier: File, jeton?: string) => {
    const donnees = new FormData();
    donnees.append('fichier', fichier);
    return fetch(url(`/import/${type}`), {
      method: 'POST',
      body: donnees,
      headers: jeton ? { 'X-Jeton-Import': jeton } : {},
    }).then((r) => lire<RapportImport>(r));
  },

  /** Adresse d'un export produit par le serveur (image du schéma ou rapport Word). */
  urlExport: (format: 'svg' | 'png' | 'pdf', t: string) => url(`/export/${format}`, { t }),
  rapportWord: (jour: string, heure: string): Promise<Blob> =>
    telechargerWord(url('/export/docx', { jour, heure })),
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
