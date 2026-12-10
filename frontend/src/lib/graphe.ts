/**
 * Parcours du graphe du réseau, côté navigateur : pré-contrôle immédiat des règles de
 * simulation (le serveur refait le même contrôle et fait foi, voir services/topologie.py).
 */

export interface Arete {
  id: string;
  a: string;
  b: string;
}

/** Postes reliés au poste de départ (parcours en largeur). */
export function atteignables(postes: string[], aretes: Arete[], depart: string): Set<string> {
  const voisins = new Map(postes.map((p): [string, string[]] => [p, []]));
  for (const { a, b } of aretes) {
    voisins.get(a)?.push(b);
    voisins.get(b)?.push(a);
  }
  const atteints = new Set([depart]);
  const aTraiter = [depart];
  while (aTraiter.length) {
    for (const voisin of voisins.get(aTraiter.shift()!) ?? []) {
      if (!atteints.has(voisin)) {
        atteints.add(voisin);
        aTraiter.push(voisin);
      }
    }
  }
  return atteints;
}

/** Sources qui ne sont plus reliées à aucun autre poste. */
export function sourcesIsolees(postes: string[], aretes: Arete[], sources: string[]): string[] {
  return sources.filter((source) => atteignables(postes, aretes, source).size <= 1);
}
