/**
 * Catastrophes naturelles simulées : quels ouvrages une zone d'effet met-elle hors service ?
 *
 * Fonctions pures. Une catastrophe est un cercle (centre en coordonnées du schéma, rayon en
 * km). Les postes et tracés de lignes sont en coordonnées du schéma : l'échelle (km par unité)
 * se déduit des postes qui ont à la fois une position sur le schéma et des coordonnées GPS.
 * Les règles de chaque type (postes, lignes, bande littorale) viennent de contraintes.yaml.
 */

import type { LigneTracee, Point, Poste, Reseau, TypeCatastrophe } from './types';

/** Échelle supposée quand aucun poste n'a de coordonnées GPS (réseau fictif de démonstration). */
const KM_PAR_UNITE_DEFAUT = 0.15;
const RAYON_TERRE_KM = 6371;
/** Nombre maximal de postes utilisés pour estimer l'échelle (limite les paires examinées). */
const POSTES_ECHELLE_MAX = 40;

/** Catastrophe posée sur la carte, avec les ouvrages qu'elle a mis hors service. */
export interface Catastrophe {
  id: string;
  /** Identifiant du type (contraintes.yaml › simulation › catastrophes). */
  type: string;
  x: number;
  y: number;
  rayon_km: number;
  /** Postes dans la zone d'effet. */
  postes: string[];
  /** Lignes mises hors service (dont celles des postes touchés). */
  lignes: string[];
}

export interface Impact {
  postes: string[];
  lignes: string[];
}

function distanceKm(a: Poste, b: Poste): number {
  const rad = Math.PI / 180;
  const dLat = ((b.latitude ?? 0) - (a.latitude ?? 0)) * rad;
  const dLon = ((b.longitude ?? 0) - (a.longitude ?? 0)) * rad;
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((a.latitude ?? 0) * rad) * Math.cos((b.latitude ?? 0) * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * RAYON_TERRE_KM * Math.asin(Math.sqrt(h));
}

/** Kilomètres représentés par une unité du schéma (médiane sur les paires de postes GPS). */
export function kmParUnite(reseau: Reseau): number {
  const reperes = reseau.postes
    .filter((p) => p.x !== null && p.y !== null && p.latitude !== null && p.longitude !== null)
    .slice(0, POSTES_ECHELLE_MAX);
  const rapports: number[] = [];
  for (let i = 0; i < reperes.length; i++) {
    for (let j = i + 1; j < reperes.length; j++) {
      const unites = Math.hypot(
        (reperes[i].x ?? 0) - (reperes[j].x ?? 0),
        (reperes[i].y ?? 0) - (reperes[j].y ?? 0),
      );
      if (unites > 0) rapports.push(distanceKm(reperes[i], reperes[j]) / unites);
    }
  }
  if (!rapports.length) return KM_PAR_UNITE_DEFAUT;
  rapports.sort((a, b) => a - b);
  return rapports[Math.floor(rapports.length / 2)];
}

/** Distance du point `p` au segment `[a, b]`. */
function distanceSegment(p: Point, a: Point, b: Point): number {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const longueur2 = dx * dx + dy * dy;
  const t =
    longueur2 === 0
      ? 0
      : Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / longueur2));
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}

/** Distance du point au rivage : plus petite distance aux côtés des contours du fond de carte. */
function distanceRivage(p: Point, reseau: Reseau): number {
  let minimum = Infinity;
  for (const polygone of reseau.fond_carte?.polygones ?? []) {
    for (const anneau of polygone) {
      for (let i = 0; i < anneau.length; i++) {
        const d = distanceSegment(p, anneau[i], anneau[(i + 1) % anneau.length]);
        if (d < minimum) minimum = d;
      }
    }
  }
  return minimum;
}

/** Points régulièrement espacés le long d'un tracé (extrémités comprises). */
function echantillonner(trace: Point[], pas: number): Point[] {
  const points: Point[] = trace.length ? [trace[0]] : [];
  for (let i = 1; i < trace.length; i++) {
    const [ax, ay] = trace[i - 1];
    const [bx, by] = trace[i];
    const n = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / pas));
    for (let k = 1; k <= n; k++) points.push([ax + ((bx - ax) * k) / n, ay + ((by - ay) * k) / n]);
  }
  return points;
}

/**
 * Postes et lignes mis hors service par une catastrophe.
 *
 * @param reseau réseau réel (les ouvrages ajoutés par la simulation ne sont pas touchés).
 * @param type règles du type de catastrophe.
 * @param centre centre de la zone, en coordonnées du schéma.
 * @param rayonKm rayon de la zone.
 */
export function evaluerImpact(
  reseau: Reseau,
  type: TypeCatastrophe,
  centre: { x: number; y: number },
  rayonKm: number,
): Impact {
  const echelle = kmParUnite(reseau);
  const rayon = rayonKm / echelle;
  const bande = type.bande_littorale_km === null ? null : type.bande_littorale_km / echelle;
  const origine: Point = [centre.x, centre.y];
  // Sans fond de carte, pas de rivage : une catastrophe littorale ne touche rien.
  if (bande !== null && !reseau.fond_carte) return { postes: [], lignes: [] };
  const surLeLittoral = (p: Point) => bande === null || distanceRivage(p, reseau) <= bande;
  const dansLaZone = (p: Point) => Math.hypot(p[0] - origine[0], p[1] - origine[1]) <= rayon;

  const postes = reseau.postes
    .filter((p) => p.x !== null && p.y !== null)
    .filter((p) => dansLaZone([p.x ?? 0, p.y ?? 0]) && surLeLittoral([p.x ?? 0, p.y ?? 0]))
    .map((p) => p.id);
  const postesTouches = new Set(type.touche_postes ? postes : []);

  const pas = Math.max(2, Math.min(rayon, bande ?? rayon) / 4);
  const traversee = (ligne: LigneTracee) =>
    ligne.trace.length >= 2 &&
    echantillonner(ligne.trace, pas).some((p) => dansLaZone(p) && surLeLittoral(p));
  const lignes = reseau.lignes
    .filter(
      (l) =>
        postesTouches.has(l.poste_a) ||
        postesTouches.has(l.poste_b) ||
        (type.touche_lignes && traversee(l)),
    )
    .map((l) => l.id);
  return { postes, lignes };
}
