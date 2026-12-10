import type { CategorieEvenement, DonneesVisualisation, LigneTracee, PeriodeEtat } from './types';

export const HEURE_MS = 3_600_000;
export const JOUR_MS = 24 * HEURE_MS;
const SEMAINE_MS = 7 * JOUR_MS;

export interface IntervalleTemps {
  debut: number;
  fin: number;
}

export interface PointCourbe {
  instant: number;
  valeur: number | null;
}

export const CATEGORIES_EVENEMENTS = {
  consignation: { libelle: 'Consignations', couleur: '#be711f' },
  indisponibilite: { libelle: 'Indisponibilités sans motif', couleur: '#677891' },
  etat_special: { libelle: 'États spéciaux', couleur: '#994980' },
} satisfies Record<CategorieEvenement, { libelle: string; couleur: string }>;

/** Le classeur utilise des dates civiles. L'arithmétique en UTC conserve ses heures. */
export function tempsCivil(date: string): number {
  return Date.parse(date.length === 10 ? `${date}T00:00:00Z` : `${date}Z`);
}

export function isoCivil(instant: number): string {
  return new Date(instant).toISOString().slice(0, 16);
}

export function semaineIso(instant: number): number {
  const jeudi = new Date(Math.floor(instant / JOUR_MS) * JOUR_MS);
  jeudi.setUTCDate(jeudi.getUTCDate() + 4 - (jeudi.getUTCDay() || 7));
  const debutAnnee = Date.UTC(jeudi.getUTCFullYear(), 0, 1);
  return Math.floor((jeudi.getTime() - debutAnnee) / SEMAINE_MS) + 1;
}

export function positionTemporelle(instant: number, intervalle: IntervalleTemps): number {
  const fraction = (instant - intervalle.debut) / (intervalle.fin - intervalle.debut);
  return Math.max(0, Math.min(1, fraction));
}

export function evenementActif(evenement: PeriodeEtat, instant: number): boolean {
  return (
    tempsCivil(evenement.debut) <= instant &&
    (evenement.fin === null || instant < tempsCivil(evenement.fin))
  );
}

export function puissancesParSemaine(
  consommations: DonneesVisualisation['consommations'],
  posteId: string,
): Map<number, number> {
  const puissances = new Map<number, number>();
  for (const mesure of consommations) {
    if (posteId && mesure.poste_id !== posteId) continue;
    puissances.set(mesure.semaine, (puissances.get(mesure.semaine) ?? 0) + mesure.valeur_mw);
  }
  return puissances;
}

export function indisponibilitesParLigne(
  indisponibilites: DonneesVisualisation['plages_hors_service'],
): Map<string, IntervalleTemps[]> {
  const index = new Map<string, IntervalleTemps[]>();
  for (const plage of indisponibilites) {
    const ligne = index.get(plage.ligne_id) ?? [];
    ligne.push({ debut: tempsCivil(plage.debut), fin: tempsCivil(plage.fin) });
    index.set(plage.ligne_id, ligne);
  }
  return index;
}

export function courbePuissance(
  intervalle: IntervalleTemps,
  puissances: ReadonlyMap<number, number>,
): PointCourbe[] {
  const points: PointCourbe[] = [];
  for (let instant = intervalle.debut; instant < intervalle.fin;) {
    const jour = new Date(instant).getUTCDay() || 7;
    const lundi = Math.floor(instant / JOUR_MS) * JOUR_MS + (8 - jour) * JOUR_MS;
    const fin = Math.min(intervalle.fin, lundi);
    const valeur = puissances.get(semaineIso(instant)) ?? null;
    points.push({ instant, valeur }, { instant: fin, valeur });
    instant = fin;
  }
  return points;
}

export function horairesCourbes(
  intervalle: IntervalleTemps,
  indisponibilites: DonneesVisualisation['plages_hors_service'],
  lignes: ReadonlySet<string>,
): number[] {
  const dernier = intervalle.fin - HEURE_MS;
  // Limite la densité sur les longues périodes. Les bascules restent visibles.
  const pas = Math.ceil((intervalle.fin - intervalle.debut) / (600 * HEURE_MS)) * HEURE_MS;
  const horaires = new Set([intervalle.debut, dernier]);
  for (let instant = intervalle.debut + pas; instant < dernier; instant += pas) {
    horaires.add(instant);
  }
  for (const plage of indisponibilites) {
    if (!lignes.has(plage.ligne_id)) continue;
    for (const borne of [plage.debut, plage.fin]) {
      const heure = Math.ceil(tempsCivil(borne) / HEURE_MS) * HEURE_MS;
      if (heure >= intervalle.debut && heure <= dernier) horaires.add(heure);
      if (heure - HEURE_MS >= intervalle.debut && heure - HEURE_MS <= dernier) {
        horaires.add(heure - HEURE_MS);
      }
    }
  }
  return [...horaires].sort((a, b) => a - b);
}

export const dateCourte = new Intl.DateTimeFormat('fr-FR', {
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
});

export const dateHeure = new Intl.DateTimeFormat('fr-FR', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'UTC',
});

export const nombreEntier = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 });
export const nombreDecimal = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 });

/** Mesures illustratives stables pour une ligne, une heure et un état donnés. */
export function mesuresSimulees(ligne: LigneTracee, instant: number, enService?: boolean) {
  if (enService === false) {
    return { courant_a: 0, tension_kv: null };
  }
  let graine = 0;
  for (const lettre of ligne.id) {
    graine = (Math.imul(graine, 31) + lettre.charCodeAt(0)) >>> 0;
  }
  const heure = Math.floor(instant / HEURE_MS);
  const cycle = Math.sin((heure / 24 + (graine % 97) / 97) * 2 * Math.PI);
  const modulation = Math.sin((heure / 168 + (graine % 37) / 37) * 2 * Math.PI);
  return {
    courant_a: Math.round(100 + (graine % 250) + 35 * cycle + 16 * modulation),
    tension_kv: Math.round(ligne.tension_kv * (1 + 0.018 * modulation - 0.009 * cycle) * 10) / 10,
  };
}

export function moyenneMesures(
  mesures: readonly { courant_a: number; tension_kv: number | null }[],
): { courant_a: number | null; tension_kv: number | null } {
  let courant = 0;
  let tension = 0;
  let tensionsRenseignees = 0;
  for (const mesure of mesures) {
    courant += mesure.courant_a;
    if (mesure.tension_kv !== null) {
      tension += mesure.tension_kv;
      tensionsRenseignees++;
    }
  }
  return {
    courant_a: mesures.length ? courant / mesures.length : null,
    tension_kv: tensionsRenseignees ? tension / tensionsRenseignees : null,
  };
}
