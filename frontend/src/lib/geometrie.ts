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

/** Place les noms de la carte autour des symboles et des étiquettes déjà posées. */
export function etiquettesCarte(postes: PostePositionne[], tailleTexte: number) {
  const occupe = postes.map(({ x, y }) => ({
    gauche: x - 12,
    droite: x + 12,
    haut: y - 12,
    bas: y + 12,
  }));
  const orientations: PositionEtiquette[] = ['droite', 'gauche', 'haut', 'bas'];
  return new Map(
    postes.map((poste) => {
      const largeur = poste.nom.length * tailleTexte * 0.58 + 6;
      const choix = [poste.etiquette, ...orientations.filter((o) => o !== poste.etiquette)];
      const candidats = [16, 28, 42].flatMap((ecart) =>
        choix.map((orientation) => {
          const position = etiquette({ ...poste, etiquette: orientation }, ecart);
          const gauche =
            position.x -
            (position.ancre === 'end' ? largeur : position.ancre === 'middle' ? largeur / 2 : 0);
          const rectangle = {
            gauche,
            droite: gauche + largeur,
            haut: position.y - tailleTexte,
            bas: position.y + 5,
          };
          return { position, rectangle };
        }),
      );
      const { position, rectangle } =
        candidats.find(({ rectangle: r }) =>
          occupe.every(
            (o) =>
              r.droite <= o.gauche || o.droite <= r.gauche || r.bas <= o.haut || o.bas <= r.haut,
          ),
        ) ?? candidats[0];
      occupe.push(rectangle);
      return [poste.id, position] as const;
    }),
  );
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
