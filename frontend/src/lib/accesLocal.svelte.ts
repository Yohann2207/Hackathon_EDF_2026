import type { CopieHorsConnexion } from './types';

const BASE_LOCALE = 'htb-consultation';
const MAGASIN = 'copies';
const CLE_COPIE = 'reseau';

interface CopieChiffree {
  sel: Uint8Array<ArrayBuffer>;
  iv: Uint8Array<ArrayBuffer>;
  contenu: ArrayBuffer;
  generee_le: string;
}

export const accesLocal = $state({
  horsConnexion: false,
  enregistreeLe: null as string | null,
  disponible: false,
  plage: null as { debut: string; fin: string } | null,
});

let copieActive: CopieHorsConnexion | null = null;
let installation: Promise<void> | undefined;

export function copieEnMemoire(): CopieHorsConnexion | null {
  return copieActive;
}

function ouvrirBase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const requete = indexedDB.open(BASE_LOCALE, 1);
    requete.onupgradeneeded = () => requete.result.createObjectStore(MAGASIN);
    requete.onsuccess = () => resolve(requete.result);
    requete.onerror = () => reject(requete.error);
  });
}

async function stockage<T>(
  mode: IDBTransactionMode,
  action: (magasin: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const base = await ouvrirBase();
  try {
    return await new Promise<T>((resolve, reject) => {
      const transaction = base.transaction(MAGASIN, mode);
      const requete = action(transaction.objectStore(MAGASIN));
      transaction.oncomplete = () => resolve(requete.result);
      transaction.onabort = () => reject(transaction.error ?? requete.error);
    });
  } finally {
    base.close();
  }
}

async function installerInterface(): Promise<void> {
  const inscription = await navigator.serviceWorker.register('/sw.js');
  if (inscription.active) return;
  const worker = inscription.installing ?? inscription.waiting;
  const indisponible = () =>
    new Error('La mise en cache de l’interface a échoué. Rechargez la page.');
  if (!worker) throw indisponible();
  await new Promise<void>((resolve, reject) => {
    function verifier() {
      if (worker?.state === 'activated') resolve();
      else if (worker?.state === 'redundant') reject(indisponible());
      else return;
      worker.removeEventListener('statechange', verifier);
    }
    worker.addEventListener('statechange', verifier);
    verifier();
  });
}

export function initialiserAccesLocal(): void {
  if (
    !import.meta.env.PROD ||
    !window.isSecureContext ||
    !('serviceWorker' in navigator) ||
    !window.indexedDB ||
    !window.crypto?.subtle
  )
    return;
  accesLocal.disponible = true;
  installation = installerInterface();
  void installation.catch(() => (accesLocal.disponible = false));
  void stockage<CopieChiffree | undefined>('readonly', (magasin) => magasin.get(CLE_COPIE))
    .then((copie) => (accesLocal.enregistreeLe = copie?.generee_le ?? null))
    .catch(() => (accesLocal.disponible = false));
}

async function cleChiffrement(phrase: string, sel: Uint8Array<ArrayBuffer>): Promise<CryptoKey> {
  const entree = await crypto.subtle.importKey(
    'raw',
    new TextEncoder().encode(phrase),
    'PBKDF2',
    false,
    ['deriveKey'],
  );
  return crypto.subtle.deriveKey(
    { name: 'PBKDF2', hash: 'SHA-256', iterations: 600_000, salt: sel },
    entree,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt'],
  );
}

function ouvrirEnMemoire(copie: CopieHorsConnexion): void {
  copieActive = copie;
  accesLocal.plage = { debut: copie.debut, fin: copie.fin };
}

export async function sauvegarderCopie(copie: CopieHorsConnexion, phrase: string): Promise<void> {
  if (!installation)
    throw new Error('La copie hors connexion exige une connexion HTTPS ou localhost.');
  await installation;
  const sel = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const cle = await cleChiffrement(phrase, sel);
  const contenu = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv },
    cle,
    new TextEncoder().encode(JSON.stringify(copie)),
  );
  const enregistrement: CopieChiffree = { sel, iv, contenu, generee_le: copie.generee_le };
  await stockage('readwrite', (magasin) => magasin.put(enregistrement, CLE_COPIE));
  accesLocal.enregistreeLe = copie.generee_le;
  ouvrirEnMemoire(copie);
}

export async function deverrouillerCopie(phrase: string): Promise<void> {
  const copie = await stockage<CopieChiffree | undefined>('readonly', (magasin) =>
    magasin.get(CLE_COPIE),
  );
  if (!copie) throw new Error('Aucune copie enregistrée dans ce navigateur.');
  const cle = await cleChiffrement(phrase, copie.sel);
  let contenu: ArrayBuffer;
  try {
    contenu = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: copie.iv }, cle, copie.contenu);
  } catch {
    throw new Error('Phrase de passe incorrecte ou copie illisible.');
  }
  const donnees = JSON.parse(new TextDecoder().decode(contenu)) as CopieHorsConnexion;
  if (donnees.version !== 1)
    throw new Error('Préparez une nouvelle copie avec la version actuelle.');
  ouvrirEnMemoire(donnees);
}

export function verrouillerCopie(): void {
  copieActive = null;
  accesLocal.plage = null;
}

export async function supprimerCopie(): Promise<void> {
  verrouillerCopie();
  if (window.indexedDB) await stockage('readwrite', (magasin) => magasin.delete(CLE_COPIE));
  accesLocal.enregistreeLe = null;
}
