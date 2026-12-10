/**
 * Géométrie du schéma : cadrage, symboles des postes, position des étiquettes,
 * milieu orienté d'une ligne (flèche de transit) et silhouette de fond.
 */

import type { Point, PositionEtiquette, Poste, Symbole } from './types';

export type PostePositionne = Poste & { x: number; y: number };

export function estPositionne(poste: Poste): poste is PostePositionne {
  return poste.x !== null && poste.y !== null;
}

/** Marge autour du réseau et de son fond de carte. */
const MARGE = 90;

/** Cadre (viewBox SVG) englobant tous les points du dessin. */
export function cadre(points: Point[]): { x: number; y: number; largeur: number; hauteur: number } {
  if (points.length === 0) return { x: 0, y: 0, largeur: 100, hauteur: 100 };
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const x = Math.min(...xs) - MARGE;
  const y = Math.min(...ys) - MARGE;
  return { x, y, largeur: Math.max(...xs) + MARGE - x, hauteur: Math.max(...ys) + MARGE - y };
}

/** Points d'un tracé au format de l'attribut SVG « points ». */
export function pointsSvg(trace: Point[]): string {
  return trace.map(([x, y]) => `${x},${y}`).join(' ');
}

/** Tracé fermé d'un anneau géographique (contour extérieur ou intérieur). */
export function anneauSvg(anneau: Point[]): string {
  return `M${anneau.map(([x, y]) => `${x},${y}`).join('L')}Z`;
}

/** Tracé SVG d'un symbole de poste, centré sur (0, 0). */
export function cheminSymbole(symbole: Symbole, r: number): string {
  switch (symbole) {
    case 'carre':
      return `M${-r},${-r}H${r}V${r}H${-r}Z`;
    case 'losange':
      return `M0,${-r * 1.3}L${r * 1.3},0L0,${r * 1.3}L${-r * 1.3},0Z`;
    case 'triangle':
      return `M0,${-r * 1.25}L${r * 1.2},${r * 0.9}L${-r * 1.2},${r * 0.9}Z`;
    default:
      return `M${-r},0A${r},${r} 0 1,0 ${r},0A${r},${r} 0 1,0 ${-r},0Z`;
  }
}

/** Position et alignement de l'étiquette d'un poste. */
export function etiquette(
  poste: PostePositionne,
  ecart = 15,
): { x: number; y: number; ancre: 'start' | 'middle' | 'end' } {
  const positions: Record<
    PositionEtiquette,
    { x: number; y: number; ancre: 'start' | 'middle' | 'end' }
  > = {
    droite: { x: poste.x + ecart, y: poste.y + 5, ancre: 'start' },
    gauche: { x: poste.x - ecart, y: poste.y + 5, ancre: 'end' },
    haut: { x: poste.x, y: poste.y - ecart, ancre: 'middle' },
    bas: { x: poste.x, y: poste.y + ecart + 10, ancre: 'middle' },
  };
  return positions[poste.etiquette] ?? positions.droite;
}

interface Rectangle {
  gauche: number;
  droite: number;
  haut: number;
  bas: number;
}

type Ancre = 'start' | 'middle' | 'end';

/** Directions essayées autour d'un symbole : (dx, dy) unitaires et ancrage du texte. */
const DIRECTIONS: { dx: number; dy: number; ancre: Ancre }[] = [
  { dx: 1, dy: 0, ancre: 'start' },
  { dx: -1, dy: 0, ancre: 'end' },
  { dx: 0, dy: -1, ancre: 'middle' },
  { dx: 0, dy: 1, ancre: 'middle' },
  { dx: 0.75, dy: -0.75, ancre: 'start' },
  { dx: -0.75, dy: -0.75, ancre: 'end' },
  { dx: 0.75, dy: 0.75, ancre: 'start' },
  { dx: -0.75, dy: 0.75, ancre: 'end' },
];
const ECARTS = [14, 24, 36, 50];
/** Demi-côté de la zone réservée à chaque symbole de poste. */
const DEMI_SYMBOLE = 13;

function recouvrement(a: Rectangle, b: Rectangle): number {
  const largeur = Math.min(a.droite, b.droite) - Math.max(a.gauche, b.gauche);
  const hauteur = Math.min(a.bas, b.bas) - Math.max(a.haut, b.haut);
  return largeur > 0 && hauteur > 0 ? largeur * hauteur : 0;
}

/**
 * Place les noms de la carte sans chevauchement : 8 directions × 4 distances autour de
 * chaque symbole ; on retient la position libre la plus proche, ou à défaut celle qui
 * recouvre le moins les symboles et les noms déjà posés. Les postes les plus entourés
 * sont traités en premier, quand il reste le plus de place autour d'eux.
 */
export function etiquettesCarte(postes: PostePositionne[], tailleTexte: number) {
  const occupe: Rectangle[] = postes.map(({ x, y }) => ({
    gauche: x - DEMI_SYMBOLE,
    droite: x + DEMI_SYMBOLE,
    haut: y - DEMI_SYMBOLE,
    bas: y + DEMI_SYMBOLE,
  }));
  const voisins = (p: PostePositionne) =>
    postes.filter((q) => q !== p && Math.hypot(q.x - p.x, q.y - p.y) < 120).length;
  const ordre = [...postes].sort((a, b) => voisins(b) - voisins(a));

  const positions = new Map<string, { x: number; y: number; ancre: Ancre }>();
  for (const poste of ordre) {
    const largeur = poste.nom.length * tailleTexte * 0.58 + 6;
    let meilleur: { position: { x: number; y: number; ancre: Ancre }; rect: Rectangle } | null =
      null;
    let meilleurScore = Infinity;
    for (const ecart of ECARTS) {
      for (const [rang, { dx, dy, ancre }] of DIRECTIONS.entries()) {
        const x = poste.x + dx * ecart;
        // Ligne de base du texte : centrée verticalement sur l'axe, ou au-dessus / dessous.
        const y =
          poste.y + dy * ecart + (dy < 0 ? 0 : dy > 0 ? tailleTexte * 0.8 : tailleTexte * 0.35);
        const gauche = ancre === 'end' ? x - largeur : ancre === 'middle' ? x - largeur / 2 : x;
        const rect = { gauche, droite: gauche + largeur, haut: y - tailleTexte, bas: y + 4 };
        const chevauchement = occupe.reduce((somme, o) => somme + recouvrement(rect, o), 0);
        // Le recouvrement prime ; à égalité, on préfère près du symbole et dans l'ordre des directions.
        const score = chevauchement * 1000 + ecart + rang;
        if (score < meilleurScore) {
          meilleurScore = score;
          meilleur = { position: { x, y, ancre }, rect };
        }
      }
      if (meilleurScore < 1000) break; // position libre trouvée à cette distance
    }
    if (meilleur) {
      occupe.push(meilleur.rect);
      positions.set(poste.id, meilleur.position);
    }
  }
  return positions;
}

/** Décalage d'un nom par rapport à son poste, en pixels à l'écran. */
export interface DecalageEtiquette {
  dx: number;
  dy: number;
  ancre: Ancre;
}

/**
 * Noms de la carte à taille constante à l'écran : le placement sans chevauchement
 * (etiquettesCarte) est calculé dans l'espace de l'écran, à l'échelle donnée
 * (unités du schéma par pixel), puis rendu sous forme de décalages en pixels.
 */
export function decalagesEtiquettes(
  postes: PostePositionne[],
  unitesParPixel: number,
  taillePx: number,
): Map<string, DecalageEtiquette> {
  const echelle = unitesParPixel > 0 && Number.isFinite(unitesParPixel) ? unitesParPixel : 1;
  const enPixels = postes.map((p) => ({ ...p, x: p.x / echelle, y: p.y / echelle }));
  const positions = etiquettesCarte(enPixels, taillePx);
  const decalages = new Map<string, DecalageEtiquette>();
  for (const poste of enPixels) {
    const position = positions.get(poste.id);
    if (position) {
      decalages.set(poste.id, {
        dx: position.x - poste.x,
        dy: position.y - poste.y,
        ancre: position.ancre,
      });
    }
  }
  return decalages;
}

/** Point à mi-longueur d'un tracé et direction (en degrés) du segment qui le porte. */
export function milieuOriente(trace: Point[]): { x: number; y: number; angle: number } {
  const segments = trace.slice(1).map((q, i) => [trace[i], q] as const);
  const longueurs = segments.map(([p, q]) => Math.hypot(q[0] - p[0], q[1] - p[1]));
  let restant = longueurs.reduce((a, b) => a + b, 0) / 2;
  for (let i = 0; i < segments.length; i++) {
    const [p, q] = segments[i];
    if (longueurs[i] > 0 && restant <= longueurs[i]) {
      const f = restant / longueurs[i];
      return {
        x: p[0] + (q[0] - p[0]) * f,
        y: p[1] + (q[1] - p[1]) * f,
        angle: (Math.atan2(q[1] - p[1], q[0] - p[0]) * 180) / Math.PI,
      };
    }
    restant -= longueurs[i];
  }
  const [x, y] = trace[trace.length - 1];
  return { x, y, angle: 0 };
}

/** Enveloppe convexe (algorithme de la chaîne monotone). */
export function enveloppeConvexe(points: Point[]): Point[] {
  const tries = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (tries.length < 3) return tries;
  const produit = (o: Point, a: Point, b: Point) =>
    (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const chaine = (liste: Point[]) => {
    const resultat: Point[] = [];
    for (const p of liste) {
      while (
        resultat.length >= 2 &&
        produit(resultat[resultat.length - 2], resultat[resultat.length - 1], p) <= 0
      ) {
        resultat.pop();
      }
      resultat.push(p);
    }
    resultat.pop();
    return resultat;
  };
  return [...chaine(tries), ...chaine([...tries].reverse())];
}

/** Silhouette de fond : enveloppe des postes, à dessiner avec un trait épais aux angles arrondis. */
export function silhouette(postes: PostePositionne[]): string {
  const contour = enveloppeConvexe(postes.map(({ x, y }) => [x, y]));
  return contour.length ? anneauSvg(contour) : '';
}
