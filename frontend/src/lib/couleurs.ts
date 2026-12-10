/** Outils de couleur pour l'affichage des gravités et des états. */

import type { ConfigPublique } from './types';
import type { FiltreDaltonisme } from './accessibilite.svelte';

const PALETTES_DALTONISME: Record<Exclude<FiltreDaltonisme, 'aucun'>, string[]> = {
  protanopie: ['#0072b2', '#e69f00', '#009e73', '#cc79a7', '#56b4e9', '#d55e00'],
  deuteranopie: ['#0072b2', '#d55e00', '#009e73', '#cc79a7', '#e69f00', '#56b4e9'],
  tritanopie: ['#b2182b', '#1b7837', '#762a83', '#a6611a', '#2166ac', '#5e3c99'],
  achromatopsie: ['#111111', '#777777', '#444444', '#aaaaaa', '#222222', '#888888'],
};
const MOTIFS_DALTONIEN = [null, '9 5', '2 4', '12 4 2 4', '5 3 1 3', '1 4'];

/** Composantes rouge, vert, bleu (0 à 255) d'une couleur « #rrggbb ». */
function composantes(couleur: string): [number, number, number] {
  const valeur = Number.parseInt(couleur.replace('#', ''), 16);
  return [(valeur >> 16) & 255, (valeur >> 8) & 255, valeur & 255];
}

/** Luminance relative (WCAG) d'une couleur « #rrggbb », de 0 (noir) à 1 (blanc). */
export function luminance(couleur: string): number {
  const [r, g, b] = composantes(couleur).map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Encre lisible (presque noire ou blanche) sur un fond donné (« #rrggbb »). */
export function encreSur(fond: string): string {
  return luminance(fond) > 0.35 ? '#0b0b0b' : '#ffffff';
}

/** Mélange une couleur « #rrggbb » avec du blanc (part de 0 à 1). */
export function eclaircir(couleur: string, part: number): string {
  if (!/^#[0-9a-f]{6}$/i.test(couleur)) return couleur;
  const melange = composantes(couleur).map((c) => Math.round(c + (255 - c) * part));
  return `#${melange.map((c) => c.toString(16).padStart(2, '0')).join('')}`;
}

/**
 * Couleur d'un tracé lisible sur le fond de la carte : sur fond sombre, une couleur très
 * foncée (ligne en service bleu nuit, par exemple) est éclaircie ; sinon, inchangée.
 */
export function lisibleSurFond(couleur: string, fondSombre: boolean): string {
  return fondSombre && luminance(couleur) < 0.1 ? eclaircir(couleur, 0.55) : couleur;
}

/** Couleurs et motifs différenciés, en complément des libellés, pour les états de ligne. */
export function styleEtat(
  config: ConfigPublique,
  cle: string,
  filtre: FiltreDaltonisme,
): { couleur: string; pointilles: string | null } {
  const style = config.etats[cle]?.style;
  if (!style) return { couleur: '#697884', pointilles: '3 6' };
  if (filtre === 'aucun') return style;

  const index = Math.max(0, Object.keys(config.etats).indexOf(cle));
  const palette = PALETTES_DALTONISME[filtre];
  return {
    couleur: palette[index % palette.length],
    pointilles: MOTIFS_DALTONIEN[index % MOTIFS_DALTONIEN.length],
  };
}

/** Icône associée au rang d'une gravité (doublée d'un libellé : jamais la couleur seule). */
export function iconeGravite(rang: number): string {
  if (rang >= 3) return '⛔';
  if (rang === 2) return '⚠';
  return 'ℹ';
}
