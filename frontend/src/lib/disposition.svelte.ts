/**
 * Disposition de la page : largeur des panneaux latéraux, réglable à la souris ou au clavier
 * (poignées entre les colonnes, comme dans VS Code) et mémorisée dans le navigateur.
 */

export type Cote = 'gauche' | 'droite';

/** Bornes et largeur initiale (pixels) de chaque panneau. */
export const LIMITES: Record<Cote, { min: number; max: number; defaut: number }> = {
  gauche: { min: 180, max: 520, defaut: 228 },
  droite: { min: 280, max: 960, defaut: 340 },
};
/** Largeur minimale laissée à la carte, au centre. */
export const LARGEUR_MIN_CARTE = 320;
/** Pas d'un appui sur une flèche du clavier (pixels). */
export const PAS_CLAVIER = 24;

const CLE_STOCKAGE = 'reseau-htb-disposition';

export const largeurs = $state<Record<Cote, number>>({
  gauche: LIMITES.gauche.defaut,
  droite: LIMITES.droite.defaut,
});

/**
 * Largeur autorisée pour un panneau : dans ses bornes, et sans réduire la carte sous
 * LARGEUR_MIN_CARTE (``disponible`` : largeur totale des trois colonnes, si connue).
 */
export function borner(cote: Cote, largeur: number, disponible?: number): number {
  const { min, max } = LIMITES[cote];
  const autre = largeurs[cote === 'gauche' ? 'droite' : 'gauche'];
  const plafond = disponible ? Math.min(max, disponible - autre - LARGEUR_MIN_CARTE) : max;
  return Math.round(Math.max(min, Math.min(plafond, largeur)));
}

export function definirLargeur(cote: Cote, largeur: number, disponible?: number): void {
  largeurs[cote] = borner(cote, largeur, disponible);
}

export function reinitialiserLargeur(cote: Cote): void {
  largeurs[cote] = LIMITES[cote].defaut;
  enregistrerDisposition();
}

/** Relit les largeurs mémorisées (ignorées si absentes ou illisibles). */
export function chargerDisposition(): void {
  try {
    const memorise = JSON.parse(localStorage.getItem(CLE_STOCKAGE) ?? '{}');
    for (const cote of ['gauche', 'droite'] as const) {
      if (typeof memorise[cote] === 'number') largeurs[cote] = borner(cote, memorise[cote]);
    }
  } catch {
    // Stockage indisponible (navigation privée…) : largeurs par défaut.
  }
}

export function enregistrerDisposition(): void {
  try {
    localStorage.setItem(CLE_STOCKAGE, JSON.stringify(largeurs));
  } catch {
    // Stockage indisponible : la disposition vaut pour la session seulement.
  }
}
