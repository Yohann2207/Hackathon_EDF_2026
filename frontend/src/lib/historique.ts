/**
 * Historique d'annulation générique (« annuler / rétablir »), sans effet de bord :
 * chaque fonction renvoie un nouvel historique.
 */

export interface Historique<T> {
  present: T;
  /** États précédents, du plus ancien au plus récent. */
  passe: T[];
  /** États annulés, que « rétablir » peut restaurer (le prochain à la fin). */
  futur: T[];
}

/** Taille maximale du passé conservé. */
const PROFONDEUR_MAX = 100;

export function nouvelHistorique<T>(initial: T): Historique<T> {
  return { present: initial, passe: [], futur: [] };
}

/** Nouvelle action : l'état courant passe dans le passé, le futur est oublié. */
export function enregistrer<T>(historique: Historique<T>, suivant: T): Historique<T> {
  return {
    present: suivant,
    passe: [...historique.passe, historique.present].slice(-PROFONDEUR_MAX),
    futur: [],
  };
}

export function peutAnnuler<T>(historique: Historique<T>): boolean {
  return historique.passe.length > 0;
}

export function peutRetablir<T>(historique: Historique<T>): boolean {
  return historique.futur.length > 0;
}

export function annuler<T>(historique: Historique<T>): Historique<T> {
  if (!peutAnnuler(historique)) return historique;
  return {
    present: historique.passe[historique.passe.length - 1],
    passe: historique.passe.slice(0, -1),
    futur: [...historique.futur, historique.present],
  };
}

export function retablir<T>(historique: Historique<T>): Historique<T> {
  if (!peutRetablir(historique)) return historique;
  return {
    present: historique.futur[historique.futur.length - 1],
    passe: [...historique.passe, historique.present],
    futur: historique.futur.slice(0, -1),
  };
}
