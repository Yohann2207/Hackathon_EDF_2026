/**
 * Scénario de simulation : lignes coupées ou remises en service, postes et lignes ajoutés.
 *
 * Fonctions pures (aucun état global) : chaque action renvoie un nouveau scénario, ce qui
 * rend l'annulation triviale (voir historique.ts). Le serveur recalcule la situation et
 * revérifie les règles (POST /api/simulation) ; le pré-contrôle local ne sert qu'à
 * répondre immédiatement.
 */

import type { RequeteSimulation } from './api';
import type { Catastrophe } from './catastrophe';
import { sourcesIsolees, type Arete } from './graphe';
import type {
  ConfigPublique,
  ContenuScenario,
  Emplacement,
  EtatReseau,
  LigneAjoutee,
  LigneTracee,
  Poste,
  PosteAjoute,
  Reseau,
} from './types';

export interface Scenario {
  horsService: string[];
  enService: string[];
  postesAjoutes: PosteAjoute[];
  lignesAjoutees: LigneAjoutee[];
  /** Catastrophes naturelles posées sur la carte (elles portent leurs lignes sinistrées). */
  catastrophes: Catastrophe[];
}

/** Outils de la barre posée sur la carte. */
export type OutilCarte =
  'selection' | 'couper' | 'hors_tension' | 'catastrophe' | 'ligne' | 'poste';

const PREFIXE_POSTE = 'SIM-P';
const PREFIXE_LIGNE = 'SIM-L';
const PREFIXE_CATASTROPHE = 'CAT-';

export function scenarioVide(): Scenario {
  return {
    horsService: [],
    enService: [],
    postesAjoutes: [],
    lignesAjoutees: [],
    catastrophes: [],
  };
}

export function estVide(s: Scenario): boolean {
  return (
    !s.horsService.length &&
    !s.enService.length &&
    !s.postesAjoutes.length &&
    !s.lignesAjoutees.length &&
    !s.catastrophes.length
  );
}

/** Lignes mises hors service par les catastrophes du scénario (sans doublon). */
export function lignesSinistrees(s: Scenario): string[] {
  return [...new Set(s.catastrophes.flatMap((c) => c.lignes))];
}

/** Scénario au format de l'API (sauvegarde, simulation). */
export function contenuScenario(s: Scenario): ContenuScenario {
  return {
    lignes_hors_service: s.horsService,
    lignes_en_service: s.enService,
    postes_ajoutes: s.postesAjoutes,
    lignes_ajoutees: s.lignesAjoutees,
    catastrophes: s.catastrophes,
  };
}

/** Scénario reconstruit depuis le format de l'API (simulation sauvegardée). */
export function depuisContenu(c: ContenuScenario): Scenario {
  return {
    horsService: c.lignes_hors_service,
    enService: c.lignes_en_service,
    postesAjoutes: c.postes_ajoutes,
    lignesAjoutees: c.lignes_ajoutees,
    catastrophes: c.catastrophes ?? [],
  };
}

export function requeteSimulation(s: Scenario, instant: string): RequeteSimulation {
  return { instant, ...contenuScenario(s) };
}

// --- Valeurs par défaut issues de la configuration -------------------------------------------

/** Premier type de poste qui n'est pas une source (comme le serveur). */
export function typeParDefaut(config: ConfigPublique): string {
  const types = Object.entries(config.types_postes);
  return (types.find(([, t]) => !t.est_source) ?? types[0])[0];
}

/** Plus petit niveau de tension déclaré. */
export function tensionParDefaut(config: ConfigPublique): number {
  return Math.min(...Object.keys(config.niveaux_tension).map(Number));
}

function prochainId(prefixe: string, existants: string[]): string {
  const numeros = existants
    .filter((id) => id.startsWith(prefixe))
    .map((id) => Number(id.slice(prefixe.length)) || 0);
  return `${prefixe}${Math.max(0, ...numeros) + 1}`;
}

// --- Actions -----------------------------------------------------------------------------------

/**
 * Coupe une ligne en service, remet en service une ligne réellement hors service, ou rend
 * son état réel à une ligne déjà simulée. Une ligne ajoutée est simplement retirée.
 */
export function basculerLigne(s: Scenario, ligneId: string, enServiceAffiche: boolean): Scenario {
  if (s.lignesAjoutees.some((l) => l.id === ligneId)) return retirerLigneAjoutee(s, ligneId);
  if (s.horsService.includes(ligneId)) {
    return { ...s, horsService: s.horsService.filter((id) => id !== ligneId) };
  }
  if (s.enService.includes(ligneId)) {
    return { ...s, enService: s.enService.filter((id) => id !== ligneId) };
  }
  return enServiceAffiche
    ? { ...s, horsService: [...s.horsService, ligneId] }
    : { ...s, enService: [...s.enService, ligneId] };
}

/**
 * Met un poste hors tension en coupant toutes ses lignes en service (une ligne ajoutée est
 * retirée). Si toutes ses lignes sont déjà coupées, rend leur état réel à celles que le
 * scénario avait coupées : le poste est remis sous tension.
 *
 * @param lignes lignes du réseau affiché (réelles et ajoutées).
 * @param enService la ligne est-elle en service dans la situation affichée ?
 */
export function mettrePosteHorsTension(
  s: Scenario,
  posteId: string,
  lignes: { id: string; poste_a: string; poste_b: string }[],
  enService: (ligneId: string) => boolean,
): Scenario {
  const siennes = lignes
    .filter((l) => l.poste_a === posteId || l.poste_b === posteId)
    .map((l) => l.id);
  const aCouper = siennes.filter(enService);
  if (aCouper.length) return aCouper.reduce((suivant, id) => basculerLigne(suivant, id, true), s);
  return siennes.reduce(
    (suivant, id) =>
      suivant.horsService.includes(id) ? basculerLigne(suivant, id, false) : suivant,
    s,
  );
}

/** Pose une catastrophe : ses lignes sont mises hors service (annulable d'un seul coup). */
export function ajouterCatastrophe(s: Scenario, catastrophe: Omit<Catastrophe, 'id'>): Scenario {
  const id = prochainId(
    PREFIXE_CATASTROPHE,
    s.catastrophes.map((c) => c.id),
  );
  return { ...s, catastrophes: [...s.catastrophes, { ...catastrophe, id }] };
}

export function retirerCatastrophe(s: Scenario, catastropheId: string): Scenario {
  return { ...s, catastrophes: s.catastrophes.filter((c) => c.id !== catastropheId) };
}

/** Informations saisies pour un poste ajouté (formulaire de pose). */
export type DetailsPoste = Pick<
  PosteAjoute,
  'nom' | 'type' | 'tension_kv' | 'consommation_mw' | 'reprise_mw'
>;

const HEURES_PAR_AN = 8760;

/** Puissance moyenne (MW) d'une commune, d'après sa consommation annuelle (open data EDF). */
export function consommationMoyenneMw(emplacement: Emplacement): number | null {
  const mwh = emplacement.consommation_mwh_an;
  return mwh == null ? null : Math.round((mwh / HEURES_PAR_AN) * 10) / 10;
}

/**
 * Valeurs proposées par défaut dans le formulaire de pose. La consommation est celle de la
 * commune (moyenne annuelle, open data EDF Corse) : un poste posé dans une commune est
 * supposé en reprendre la charge.
 */
export function detailsParDefaut(emplacement: Emplacement, config: ConfigPublique): DetailsPoste {
  return {
    nom: emplacement.nom,
    type: typeParDefaut(config),
    tension_kv: tensionParDefaut(config),
    consommation_mw: consommationMoyenneMw(emplacement),
    reprise_mw: {},
  };
}

export function ajouterPoste(
  s: Scenario,
  emplacement: Emplacement,
  details: DetailsPoste,
): Scenario {
  const poste: PosteAjoute = {
    id: prochainId(
      PREFIXE_POSTE,
      s.postesAjoutes.map((p) => p.id),
    ),
    emplacement_id: emplacement.id,
    ...details,
  };
  return { ...s, postesAjoutes: [...s.postesAjoutes, poste] };
}

/** Remplace les informations d'un poste ajouté (même emplacement, mêmes lignes). */
export function modifierPoste(s: Scenario, posteId: string, details: DetailsPoste): Scenario {
  return {
    ...s,
    postesAjoutes: s.postesAjoutes.map((p) => (p.id === posteId ? { ...p, ...details } : p)),
  };
}

/** Informations saisies pour une ligne ajoutée (formulaire de tracé). */
export type DetailsLigne = Pick<LigneAjoutee, 'tension_kv' | 'type_liaison'>;

/** Valeurs proposées par défaut : plus petite tension, premier type de liaison. */
export function detailsLigneParDefaut(config: ConfigPublique): DetailsLigne {
  return {
    tension_kv: tensionParDefaut(config),
    type_liaison: Object.keys(config.liaisons.types)[0] ?? null,
  };
}

export function ajouterLigne(
  s: Scenario,
  posteA: string,
  posteB: string,
  details: DetailsLigne,
): Scenario {
  const ligne: LigneAjoutee = {
    id: prochainId(
      PREFIXE_LIGNE,
      s.lignesAjoutees.map((l) => l.id),
    ),
    poste_a: posteA,
    poste_b: posteB,
    ...details,
  };
  return { ...s, lignesAjoutees: [...s.lignesAjoutees, ligne] };
}

/** Change la tension ou le type d'une ligne ajoutée (mêmes extrémités). */
export function modifierLigne(s: Scenario, ligneId: string, details: DetailsLigne): Scenario {
  return {
    ...s,
    lignesAjoutees: s.lignesAjoutees.map((l) => (l.id === ligneId ? { ...l, ...details } : l)),
  };
}

export function retirerLigneAjoutee(s: Scenario, ligneId: string): Scenario {
  return {
    ...s,
    lignesAjoutees: s.lignesAjoutees.filter((l) => l.id !== ligneId),
    horsService: s.horsService.filter((id) => id !== ligneId),
  };
}

/** Retire un poste ajouté, avec les lignes ajoutées qui y aboutissent. */
export function retirerPoste(s: Scenario, posteId: string): Scenario {
  const lignes = s.lignesAjoutees.filter((l) => l.poste_a === posteId || l.poste_b === posteId);
  return lignes.reduce((suivant, l) => retirerLigneAjoutee(suivant, l.id), {
    ...s,
    postesAjoutes: s.postesAjoutes.filter((p) => p.id !== posteId),
  });
}

// --- Réseau dessiné -------------------------------------------------------------------------

/** Réseau réel complété par les ouvrages ajoutés (tracés droits). */
export function etendreReseau(reseau: Reseau, s: Scenario): Reseau {
  if (!s.postesAjoutes.length && !s.lignesAjoutees.length) return reseau;
  const emplacements = new Map(reseau.emplacements.map((e) => [e.id, e]));
  const nouveauxPostes: Poste[] = s.postesAjoutes.flatMap((ajout) => {
    const emplacement = emplacements.get(ajout.emplacement_id);
    if (!emplacement) return [];
    return [
      {
        id: ajout.id,
        nom: ajout.nom || emplacement.nom,
        type: ajout.type,
        tension_kv: ajout.tension_kv,
        x: emplacement.x,
        y: emplacement.y,
        etiquette: 'droite',
        latitude: null,
        longitude: null,
        reprise_mw: ajout.reprise_mw ?? {},
      },
    ];
  });
  const postes = [...reseau.postes, ...nouveauxPostes];
  const parId = new Map(postes.map((p) => [p.id, p]));
  const nouvellesLignes: LigneTracee[] = s.lignesAjoutees.flatMap((ajout) => {
    const a = parId.get(ajout.poste_a);
    const b = parId.get(ajout.poste_b);
    if (!a || !b) return [];
    const trace: LigneTracee['trace'] =
      a.x !== null && a.y !== null && b.x !== null && b.y !== null
        ? [
            [a.x, a.y],
            [b.x, b.y],
          ]
        : [];
    return [
      {
        id: ajout.id,
        nom: `${a.nom} - ${b.nom}`,
        poste_a: a.id,
        poste_b: b.id,
        tension_kv: ajout.tension_kv,
        longueur_km: null,
        via: [],
        trace,
      },
    ];
  });
  return { ...reseau, postes, lignes: [...reseau.lignes, ...nouvellesLignes] };
}

/** Texte comparable : sans accents, casse, espaces, tirets ni apostrophes. */
export function normaliser(texte: string): string {
  return texte
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]/g, '');
}

/**
 * Emplacements dont le nom contient le texte saisi : ceux qui commencent par ce texte
 * d'abord, puis les plus peuplés.
 */
export function rechercherEmplacements(liste: Emplacement[], texte: string): Emplacement[] {
  const cle = normaliser(texte);
  if (!cle) return liste;
  return liste
    .map((e) => ({ e, position: normaliser(e.nom).indexOf(cle) }))
    .filter(({ position }) => position >= 0)
    .sort(
      (a, b) =>
        Number(a.position !== 0) - Number(b.position !== 0) ||
        (b.e.population ?? 0) - (a.e.population ?? 0),
    )
    .map(({ e }) => e);
}

/** Emplacements encore libres (sans poste ajouté). */
export function emplacementsLibres(reseau: Reseau, s: Scenario): Emplacement[] {
  const occupes = new Set(s.postesAjoutes.map((p) => p.emplacement_id));
  return reseau.emplacements.filter((e) => !occupes.has(e.id));
}

// --- Règle « ne pas isoler une source » (pré-contrôle) -----------------------------------------

/**
 * Message de refus si le passage de `courant` à `suivant` isole une source, sinon null.
 *
 * L'état réel d'une ligne se déduit de la situation affichée (calculée pour `courant`) :
 * une ligne coupée par le scénario était en service, une ligne remise en service ne l'était pas.
 */
export function refusIsolement(
  reseau: Reseau,
  config: ConfigPublique,
  etat: EtatReseau | null,
  courant: Scenario,
  suivant: Scenario,
): string | null {
  const regles = config.regles_simulation;
  if (!regles.interdire_isolement_source || !etat?.temporalite) return null;
  const affiche = new Map(etat.lignes.map((e) => [e.ligne_id, e.en_service]));
  const reel = (id: string) =>
    courant.horsService.includes(id)
      ? true
      : courant.enService.includes(id)
        ? false
        : (affiche.get(id) ?? true);

  const isolees = (s: Scenario) => {
    const r = etendreReseau(reseau, s);
    const aretes: Arete[] = r.lignes
      .filter((l) =>
        s.horsService.includes(l.id) ? false : s.enService.includes(l.id) ? true : reel(l.id),
      )
      .map((l) => ({ id: l.id, a: l.poste_a, b: l.poste_b }));
    const sources = r.postes
      .filter((p) => config.types_postes[p.type]?.est_source)
      .map((p) => p.id);
    return sourcesIsolees(
      r.postes.map((p) => p.id),
      aretes,
      sources,
    );
  };
  const avant = new Set(isolees(courant));
  const nouvelles = isolees(suivant).filter((id) => !avant.has(id));
  if (!nouvelles.length) return null;
  const nom = (id: string) => reseau.postes.find((p) => p.id === id)?.nom ?? id;
  return nouvelles
    .map((id) => regles.message_source_isolee.replace('{id}', id).replace('{nom}', nom(id)))
    .join(' ');
}
