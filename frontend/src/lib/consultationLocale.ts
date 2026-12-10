import type {
  CopieHorsConnexion,
  DiffReseau,
  DonneesVisualisation,
  EtatReseau,
  PeriodeEtat,
  SchemaPoste,
  Transit,
  TransitsReseau,
} from './types';
import { tempsCivil } from './visualisation';

function dateApi(temps: number): string {
  return new Date(temps).toISOString().slice(0, 19);
}

function dernierePosition(taille: number, avantOuEgal: (indice: number) => boolean): number {
  let debut = 0;
  let fin = taille;
  while (debut < fin) {
    const milieu = Math.floor((debut + fin) / 2);
    if (avantOuEgal(milieu)) debut = milieu + 1;
    else fin = milieu;
  }
  return debut - 1;
}

export function etatLocal(copie: CopieHorsConnexion, date: string): EtatReseau {
  const temps = tempsCivil(date);
  const instant = dateApi(temps);
  const situations = copie.situations;
  const indice = dernierePosition(
    situations.length,
    (indice) => tempsCivil(situations[indice].instant) <= temps,
  );
  if (indice >= 0 && temps < tempsCivil(copie.fin)) {
    return { ...situations[indice], instant };
  }
  return {
    instant,
    maintenant: copie.config.maintenant,
    temporalite: null,
    simulation: false,
    lignes: [],
    contraintes: [],
    analyse_n1_disponible: false,
    risques_n1: [],
    secours: [],
    estimations: [],
  };
}

export function diffLocal(copie: CopieHorsConnexion, t1: string, t2: string): DiffReseau {
  const avant = etatLocal(copie, t1);
  const apres = etatLocal(copie, t2);
  const diff: DiffReseau = {
    t1: avant.instant,
    t2: apres.instant,
    donnees_disponibles: avant.temporalite !== null && apres.temporalite !== null,
    changements: [],
    lignes_ajoutees: [],
    contraintes_apparues: [],
    contraintes_disparues: [],
    nb_contraintes_maintenues: 0,
  };
  if (!diff.donnees_disponibles) return diff;
  const etatsAvant = new Map(avant.lignes.map((ligne) => [ligne.ligne_id, ligne]));
  for (const ligne of apres.lignes) {
    const precedent = etatsAvant.get(ligne.ligne_id);
    if (!precedent) continue;
    const etat_modifie = precedent.etat !== ligne.etat;
    const annotation_modifiee = precedent.annotation !== ligne.annotation;
    if (etat_modifie || annotation_modifiee) {
      diff.changements.push({
        ligne_id: ligne.ligne_id,
        avant: precedent,
        apres: ligne,
        etat_modifie,
        annotation_modifiee,
      });
    }
  }
  const contraintesAvant = new Set(avant.contraintes.map((contrainte) => contrainte.id));
  const contraintesApres = new Set(apres.contraintes.map((contrainte) => contrainte.id));
  diff.contraintes_apparues = apres.contraintes.filter((c) => !contraintesAvant.has(c.id));
  diff.contraintes_disparues = avant.contraintes.filter((c) => !contraintesApres.has(c.id));
  diff.nb_contraintes_maintenues = [...contraintesApres].filter((id) =>
    contraintesAvant.has(id),
  ).length;
  return diff;
}

function intersecte(periode: { debut: string; fin: string | null }, debut: string, fin: string) {
  return periode.debut < fin && (periode.fin === null || periode.fin > debut);
}

export function evenementsLocaux(
  copie: CopieHorsConnexion,
  debut: string,
  fin: string,
): PeriodeEtat[] {
  const borneDebut = dateApi(tempsCivil(debut));
  const borneFin = dateApi(tempsCivil(fin));
  return copie.evenements.filter((periode) => intersecte(periode, borneDebut, borneFin));
}

export function visuelLocal(
  copie: CopieHorsConnexion,
  debut: string,
  fin: string,
): DonneesVisualisation {
  const borneDebut = dateApi(tempsCivil(debut));
  const borneFin = dateApi(tempsCivil(fin));
  return {
    consommations: copie.visualisation.consommations,
    evenements: copie.visualisation.evenements.filter((periode) =>
      intersecte(periode, borneDebut, borneFin),
    ),
    plages_hors_service: copie.visualisation.plages_hors_service
      .filter((plage) => intersecte(plage, borneDebut, borneFin))
      .map((plage) => ({
        ...plage,
        debut: plage.debut < borneDebut ? borneDebut : plage.debut,
        fin: plage.fin > borneFin ? borneFin : plage.fin,
      })),
  };
}

export function transitsLocaux(copie: CopieHorsConnexion, date: string): TransitsReseau {
  const temps = tempsCivil(date);
  const instant = dateApi(temps);
  const transits: Transit[] = [];
  if (instant < copie.debut || instant >= copie.fin) return { instant, transits };
  const secondes = temps / 1000;
  for (const [ligne_id, serie] of Object.entries(copie.transits)) {
    const indice = dernierePosition(serie.secondes.length, (i) => serie.secondes[i] <= secondes);
    if (indice >= 0 && serie.secondes[indice] > secondes - copie.validite_transits_secondes) {
      transits.push({
        ligne_id,
        horodatage: dateApi(serie.secondes[indice] * 1000),
        valeur_mw: serie.puissances_mw[indice],
      });
    }
  }
  return { instant, transits };
}

export function schemaLocal(copie: CopieHorsConnexion, posteId: string, date: string): SchemaPoste {
  const schema = copie.schemas[posteId];
  if (!schema) throw new Error('Ce poste ne figure pas dans la copie hors connexion.');
  const etat = etatLocal(copie, date);
  if (!etat.temporalite) throw new Error('Aucun état de référence pour cette date.');
  const parLigne = new Map(etat.lignes.map((ligne) => [ligne.ligne_id, ligne]));
  const departs = schema.departs.map((depart) => {
    const ligne = parLigne.get(depart.ligne_id);
    return ligne ? { ...depart, etat: ligne.etat, en_service: ligne.en_service } : depart;
  });
  const contraintes = etat.contraintes.filter(
    (c) =>
      c.postes.includes(posteId) || departs.some((depart) => c.lignes.includes(depart.ligne_id)),
  );
  return { ...schema, instant: etat.instant, departs, contraintes };
}
