/**
 * Jauge de santé du réseau : un score de 0 à 100 résumant la situation affichée.
 *
 * Le score part de 100 et perd des points pour chaque anomalie (poste hors tension, risque N-1,
 * secours insuffisant, ligne indisponible). Les pénalités et les seuils viennent de la
 * configuration (application.yaml › sante_reseau) ; ce module ne contient aucune valeur codée.
 */

import type { EtatReseau, ParametresSanteReseau } from './types';

export type NiveauSante = 'bon' | 'vigilance' | 'critique';

/** Une cause de perte de points, affichée sous la jauge. */
export interface FacteurSante {
  /** Texte au singulier ou au pluriel, ex. « 2 postes hors tension ». */
  libelle: string;
  /** Points perdus (positif). */
  points: number;
}

export interface SanteReseau {
  /** Score entier de 0 (très dégradé) à 100 (aucune anomalie). */
  score: number;
  niveau: NiveauSante;
  /** Causes, de la plus lourde à la plus légère. */
  facteurs: FacteurSante[];
}

function pluriel(n: number, singulier: string, plurielTexte: string): string {
  return `${n} ${n > 1 ? plurielTexte : singulier}`;
}

/** Nombre de postes distincts cités par les contraintes dont l'identifiant commence ainsi. */
function postesDistincts(
  etat: EtatReseau,
  filtre: (c: EtatReseau['contraintes'][number]) => boolean,
) {
  return new Set(etat.contraintes.filter(filtre).flatMap((c) => c.postes)).size;
}

/** Niveau correspondant à un score, d'après les seuils de la configuration. */
export function niveauSante(score: number, parametres: ParametresSanteReseau): NiveauSante {
  if (score >= parametres.seuil_bon) return 'bon';
  return score >= parametres.seuil_vigilance ? 'vigilance' : 'critique';
}

/**
 * Calcule la santé d'une situation. Renvoie `null` si la date n'est pas couverte par les
 * données (aucun score n'aurait de sens).
 */
export function calculerSante(
  etat: EtatReseau | null,
  parametres: ParametresSanteReseau,
): SanteReseau | null {
  if (!etat || etat.temporalite === null) return null;
  const horsTension = postesDistincts(etat, (c) => c.id.startsWith('TOPO-HT-'));
  const secours = postesDistincts(etat, (c) => c.origine === 'secours');
  const risques = etat.analyse_n1_disponible ? etat.risques_n1.length : 0;
  const indisponibles = etat.lignes.filter((l) => !l.en_service).length;

  const facteurs: FacteurSante[] = [
    {
      libelle: pluriel(horsTension, 'poste hors tension', 'postes hors tension'),
      points: horsTension * parametres.penalite_poste_hors_tension,
    },
    {
      libelle: pluriel(secours, 'poste au secours insuffisant', 'postes au secours insuffisant'),
      points: secours * parametres.penalite_secours_insuffisant,
    },
    {
      libelle: pluriel(risques, 'risque N-1', 'risques N-1'),
      points: risques * parametres.penalite_risque_n1,
    },
    {
      libelle: pluriel(indisponibles, 'ligne indisponible', 'lignes indisponibles'),
      points: indisponibles * parametres.penalite_ligne_indisponible,
    },
  ]
    .filter((f) => f.points > 0)
    .sort((a, b) => b.points - a.points);

  const perdus = facteurs.reduce((somme, f) => somme + f.points, 0);
  const score = Math.max(0, Math.min(100, Math.round(100 - perdus)));
  return { score, niveau: niveauSante(score, parametres), facteurs };
}
