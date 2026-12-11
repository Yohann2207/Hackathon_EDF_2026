/**
 * Préchargement de la vue 3D : données de la carte, code three.js et photographie aérienne,
 * lancés dès que l'utilisateur s'approche du bouton (survol, focus). Au clic, tout est
 * souvent déjà prêt : la vue s'ouvre sans attente ni écran noir.
 */

import { api } from './api';
import type { Carte3D } from './types';

export interface Preparation3D {
  donnees: Carte3D;
  module: typeof import('./scene3d');
}

let derniere: { cle: string; promesse: Promise<Preparation3D> } | null = null;

/** Prépare (une seule fois par instant et simulation) tout ce que la vue 3D affichera. */
export function precharger3d(instant: string, scenario: number | null): Promise<Preparation3D> {
  const cle = `${instant}|${scenario ?? 'reel'}`;
  if (derniere?.cle === cle) return derniere.promesse;
  const promesse = (async () => {
    const [donnees, module] = await Promise.all([
      api.carte3d(instant, scenario),
      import('./scene3d'),
      import('../components/Carte3D.svelte'),
    ]);
    // La photographie (≈ 3 Mo) part dans le cache du navigateur ; la scène la relira de là.
    const url = donnees.relief?.orthophoto?.url;
    if (url) {
      const image = new Image();
      image.src = url;
      await image.decode().catch(() => undefined);
    }
    return { donnees, module };
  })();
  // Une préparation échouée n'est pas gardée : le prochain essai recommencera.
  promesse.catch(() => {
    if (derniere?.promesse === promesse) derniere = null;
  });
  derniere = { cle, promesse };
  return promesse;
}
