<!--
  Carte du réseau (schéma SVG) : fond géographique (mer, côte ombrée et lignes d'eau),
  lignes colorées selon leur état (liseré clair pour la lisibilité), postes (symbole selon le
  type, remplissage selon la contrainte la plus grave), noms, transformateurs, transits (flux
  animés dans le sens du transit et étiquettes en MW) et lignes critiques (risques N-1, halo
  pulsé). Zoom et déplacement à la souris (d3-zoom) ; symboles et textes gardent la même
  taille à l'écran quel que soit le zoom. Au survol, une info-bulle résume l'ouvrage ; un clic
  ouvre ses détails (fenêtre gérée par le parent).
  En simulation, les ouvrages ajoutés sont dessinés en violet pointillé, et les emplacements
  où l'on peut créer un poste apparaissent en transparence (outil « ajouter un poste »).
  Couleurs, motifs et épaisseurs métier viennent de la configuration (GET /api/config).
  Le dessin utilise des attributs de présentation : l'export SVG / PNG garde son apparence ;
  les effets réservés à l'écran (animations, survol) portent data-export="ignorer".
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import { select } from 'd3-selection';
  import { zoom, zoomIdentity, zoomTransform, type D3ZoomEvent, type ZoomBehavior } from 'd3-zoom';
  import { lireElementAuClic, preferences } from '../lib/accessibilite.svelte';
  import { kmParUnite } from '../lib/catastrophe';
  import { lisibleSurFond, styleEtat } from '../lib/couleurs';
  import {
    anneauSvg,
    cadre,
    cheminSymbole,
    decalagesEtiquettes,
    estPositionne,
    etiquette,
    milieuOriente,
    pointsSvg,
    silhouette,
    type DecalageEtiquette,
    type PostePositionne,
  } from '../lib/geometrie';
  import type { OutilCarte } from '../lib/scenario';
  import type {
    ConfigPublique,
    Emplacement,
    EtatReseau,
    LigneTracee,
    Point,
    ProductionCommune,
    Reseau,
    ReseauHta,
    TransitsReseau,
  } from '../lib/types';

  type Cible = { type: 'ligne' | 'poste'; id: string };

  interface Props {
    reseau: Reseau;
    config: ConfigPublique;
    etat: EtatReseau | null;
    couches: Record<string, boolean>;
    transits?: TransitsReseau | null;
    /** Lignes à entourer (mode comparaison : lignes qui changent d'état). */
    lignesEnEvidence?: Set<string>;
    selection?: Cible | null;
    titre?: string;
    /** Élément SVG, exposé au parent pour l'export. */
    svg?: SVGSVGElement;
    onselection?: (cible: Cible & { x: number; y: number }) => void;
    /** Outil actif de la barre de simulation (change le curseur). */
    outil?: OutilCarte;
    /** Ouvrages (postes et lignes) ajoutés par la simulation. */
    ajouts?: Set<string>;
    /** Emplacements libres à proposer (outil « ajouter un poste »). */
    emplacements?: Emplacement[];
    /** Premier poste choisi pour une nouvelle ligne. */
    posteEnAttente?: string | null;
    onemplacement?: (emplacementId: string) => void;
    /** Zones d'effet des catastrophes simulées (centre en coordonnées du schéma, rayon en unités). */
    zones?: { id: string; x: number; y: number; rayon: number; couleur: string }[];
    /** Clic sur la carte avec l'outil « catastrophe » : coordonnées du schéma. */
    onfond?: (x: number, y: number) => void;
    /** Couche « réseau HTA » (open data), si chargée. */
    hta?: ReseauHta | null;
    /** Couche « production installée » (open data), si chargée. */
    production?: ProductionCommune[] | null;
    /** Carte agrandie (panneaux latéraux masqués) et bouton pour basculer ce mode. */
    agrandie?: boolean;
    onagrandir?: () => void;
    /** Demande de recentrage sur un ouvrage (traitée une fois par numéro). */
    focus?: { type: 'ligne' | 'poste'; id: string; numero: number } | null;
  }

  let {
    reseau,
    config,
    etat,
    couches,
    transits = null,
    lignesEnEvidence = new Set<string>(),
    selection = null,
    titre,
    svg = $bindable(),
    onselection,
    outil = 'selection',
    ajouts = new Set<string>(),
    emplacements = [],
    posteEnAttente = null,
    onemplacement,
    zones = [],
    onfond,
    hta = null,
    production = null,
    agrandie = false,
    onagrandir,
    focus = null,
  }: Props = $props();

  /** Préfixe unique des identifiants SVG (deux cartes côte à côte en comparaison). */
  const uid = $props.id();

  const COULEUR_EVIDENCE = '#6a4ce2';
  const COULEUR_RISQUE = '#fbb315';
  const COULEUR_SELECTION = '#1057c8';
  const POINTILLES_AJOUT = '10 5';
  /** Au-delà, les noms des emplacements ne s'affichent qu'au survol (lisibilité). */
  const MAX_NOMS_EMPLACEMENTS = 25;
  /** Tailles à l'écran, en pixels, quel que soit le zoom. */
  const RAYON_POSTE_PX = 6.5;
  const RAYON_SOURCE_PX = 8.5;
  const TAILLE_NOM_PX = 11.5;
  const TAILLE_PETIT_TEXTE_PX = 10.5;
  /** Écart entre un poste et son nom quand la configuration en fixe le côté (schéma). */
  const ECART_NOM_PX = 12;
  const ZOOM_MIN = 0.5;
  const ZOOM_MAX = 24;
  /** Les noms sont replacés à chaque palier de zoom (facteur 1,5), pas à chaque cran. */
  const PALIER_ZOOM_NOMS = 1.5;
  /** Longueurs proposées pour l'échelle graphique (km). */
  const LONGUEURS_ECHELLE_KM = [1, 2, 5, 10, 20, 25, 50, 100, 200];
  const LARGEUR_MIN_ECHELLE_PX = 64;
  /** En deçà de cette largeur (mini-carte), l'échelle graphique n'est pas affichée. */
  const LARGEUR_MIN_CARTE_ECHELLE_PX = 560;
  /**
   * Déplacement (pixels) toléré entre l'appui et le relâchement pour compter un clic.
   * Par défaut, d3-zoom vaut 0 : le moindre tremblement de la souris transformait le clic
   * en glisser, et le clic sur une ligne ou un poste était ignoré.
   */
  const TOLERANCE_CLIC_PX = 6;
  const DUREE_ANIMATION_MS = 380;
  /** Zoom minimal quand la carte se recentre sur un ouvrage cité dans un panneau. */
  const ZOOM_FOCUS = 2.4;
  /** Durée de l'éclair qui signale une ligne dont l'état vient de changer. */
  const DUREE_ECLAIR_MS = 1600;
  /** Au-delà de cette distance (pixels) entre un poste et son nom, un trait les relie. */
  const DISTANCE_TRAIT_RAPPEL_PX = 24;
  /**
   * Zoom à partir duquel les valeurs de transit (MW) s'affichent sur toutes les lignes ;
   * en deçà, seulement sur la ligne survolée ou choisie (les flux animés restent visibles).
   */
  const ZOOM_VALEURS_TRANSIT = 1.8;

  /**
   * Police des textes de la carte, écrite dans le SVG : un export (SVG, PNG) n'a pas accès
   * aux polices de la page et retomberait sinon sur une police à empattements.
   */
  const POLICE_CARTE = "'Work Sans', 'Segoe UI', Arial, sans-serif";
  const POLICE_DYSLEXIE = "OpenDyslexic, 'Comic Sans MS', 'Trebuchet MS', sans-serif";

  /** Couleurs du fond et des textes de la carte, selon le thème. */
  const PALETTES = {
    clair: {
      merCentre: '#f1f7fd',
      merBord: '#d3e4f4',
      points: '#b9cfe6',
      terre: '#fdfcf8',
      ombreTerre: '#b4c8e0',
      cote: '#7d9fc8',
      vagueProche: '#c6dbf0',
      vagueLointaine: '#dbe8f5',
      encre: '#0e1a33',
      halo: '#ffffff',
      lisere: '#ffffff',
      contourPoste: '#001a70',
      fondPoste: '#ffffff',
      secondaire: '#5a6984',
      flux: '#ffffff',
    },
    sombre: {
      merCentre: '#132552',
      merBord: '#081230',
      points: '#1d3266',
      terre: '#182a55',
      ombreTerre: '#040a1c',
      cote: '#4e74c6',
      vagueProche: '#1a3064',
      vagueLointaine: '#132657',
      encre: '#e7edfa',
      halo: '#0b1430',
      lisere: '#0b1430',
      contourPoste: '#e7edfa',
      fondPoste: '#111b33',
      secondaire: '#9eadcb',
      flux: '#ffffff',
    },
  } as const;

  let conteneur = $state<HTMLDivElement | undefined>();
  let largeurSvg = $state(0);
  let hauteurSvg = $state(0);
  let transformation = $state('');
  let groupe = $state<SVGGElement | undefined>();
  let facteurZoom = $state(1);
  let enDeplacement = $state(false);
  let survol = $state<(Cible & { x: number; y: number }) | null>(null);
  let controleZoom: ZoomBehavior<SVGSVGElement, unknown> | undefined;
  let animation = 0;
  /** Lignes dont l'état vient de changer (éclair), et états précédents pour les détecter. */
  let lignesChangees = $state<Set<string>>(new Set());
  let etatsPrecedents = new Map<string, string>();
  let minuterieEclair: ReturnType<typeof setTimeout> | undefined;

  /** Identifiant de l'ouvrage survolé (ne change pas à chaque mouvement de la souris). */
  const idSurvole = $derived(survol?.id ?? null);
  const sombre = $derived(preferences.theme === 'sombre');
  const palette = $derived(sombre ? PALETTES.sombre : PALETTES.clair);

  /** Réseau HTA regroupé en un seul tracé par nature (des milliers de tronçons). */
  const tracesHta = $derived.by(() => {
    const parNature: Record<string, string[]> = {};
    for (const { nature, points } of hta?.traces ?? []) {
      (parNature[nature] ??= []).push(`M${points.map(([x, y]) => `${x},${y}`).join('L')}`);
    }
    return Object.entries(parNature).map(([nature, morceaux]) => ({
      nature,
      d: morceaux.join(''),
    }));
  });
  /** Rayon d'un cercle de production : surface proportionnelle à la puissance installée. */
  const rayonProduction = (mw: number) => 3 + Math.sqrt(mw) * 1.6;

  const postes = $derived(reseau.postes.filter(estPositionne));
  const nomsEmplacements = $derived(emplacements.length <= MAX_NOMS_EMPLACEMENTS);
  const lignes = $derived(reseau.lignes.filter((ligne) => ligne.trace.length >= 2));
  const fond = $derived(reseau.fond_carte);
  const vue = $derived(
    cadre([...postes.map(({ x, y }): Point => [x, y]), ...(fond?.polygones.flat(2) ?? [])]),
  );
  const polygones = $derived(fond?.polygones.map((p) => p.map(anneauSvg).join(' ')) ?? []);
  const contour = $derived(fond ? '' : silhouette(postes));

  /** Pixels à l'écran par unité du schéma (zoom 1), d'après la taille réelle du SVG. */
  const pixelsParUnite = $derived(
    largeurSvg > 0 && hauteurSvg > 0
      ? Math.min(largeurSvg / vue.largeur, hauteurSvg / vue.hauteur)
      : 1,
  );
  /** Unités du schéma par pixel à l'écran, au zoom courant (tailles constantes à l'écran). */
  const unite = $derived(1 / (pixelsParUnite * facteurZoom));
  const zoomNoms = $derived(
    PALIER_ZOOM_NOMS ** Math.round(Math.log(facteurZoom) / Math.log(PALIER_ZOOM_NOMS)),
  );
  /** Placement des noms sur la carte géographique (recalculé par palier de zoom). */
  const decalages = $derived(
    fond ? decalagesEtiquettes(postes, 1 / (pixelsParUnite * zoomNoms), TAILLE_NOM_PX) : null,
  );

  const etatParLigne = $derived(new Map((etat?.lignes ?? []).map((e) => [e.ligne_id, e])));
  const transitParLigne = $derived(
    new Map((transits?.transits ?? []).map((t) => [t.ligne_id, t.valeur_mw])),
  );
  const lignesCritiques = $derived(new Set((etat?.risques_n1 ?? []).map((r) => r.ligne_id)));
  /** Gravité la plus élevée des contraintes qui citent chaque poste. */
  const graviteParPoste = $derived.by(() => {
    const plusGrave: Record<string, string> = {};
    for (const contrainte of etat?.contraintes ?? []) {
      for (const poste of contrainte.postes) {
        const actuelle = plusGrave[poste];
        if (!actuelle || rang(contrainte.gravite) > rang(actuelle)) {
          plusGrave[poste] = contrainte.gravite;
        }
      }
    }
    return plusGrave;
  });
  /** Nombre et puissance cumulée des transformateurs de chaque poste. */
  const transformateursParPoste = $derived.by(() => {
    const cumuls: Record<string, { nombre: number; mva: number }> = {};
    for (const t of reseau.transformateurs) {
      const cumul = cumuls[t.poste_id] ?? { nombre: 0, mva: 0 };
      cumuls[t.poste_id] = { nombre: cumul.nombre + 1, mva: cumul.mva + t.puissance_mva };
    }
    return cumuls;
  });

  /** Échelle graphique (carte géographique seulement) : longueur ronde en km et en pixels. */
  const kmUnite = $derived(fond ? kmParUnite(reseau) : null);
  const echelle = $derived.by(() => {
    if (!kmUnite || largeurSvg < LARGEUR_MIN_CARTE_ECHELLE_PX) return null;
    const pixelsParKm = (pixelsParUnite * facteurZoom) / kmUnite;
    const km =
      LONGUEURS_ECHELLE_KM.find((longueur) => longueur * pixelsParKm >= LARGEUR_MIN_ECHELLE_PX) ??
      LONGUEURS_ECHELLE_KM[LONGUEURS_ECHELLE_KM.length - 1];
    return { km, pixels: km * pixelsParKm };
  });

  /** Contenu de l'info-bulle de l'ouvrage survolé. */
  const infobulle = $derived.by(() => {
    if (!survol || enDeplacement) return null;
    if (survol.type === 'ligne') {
      const ligne = reseau.lignes.find((l) => l.id === survol?.id);
      if (!ligne) return null;
      const style = styleLigne(ligne);
      const transit = transitParLigne.get(ligne.id);
      const details = [`${ligne.tension_kv} kV`];
      if (ligne.longueur_km) details.push(`${ligne.longueur_km.toLocaleString('fr-FR')} km`);
      return {
        titre: ligne.nom,
        pastille: style.couleur,
        etat: style.libelle,
        details: details.join(' · '),
        transit:
          transit !== undefined && Math.abs(transit) >= 0.05
            ? `${Math.abs(transit).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} MW transités`
            : null,
        alerte: lignesCritiques.has(ligne.id) ? 'Ligne critique : risque N-1' : null,
      };
    }
    const poste = reseau.postes.find((p) => p.id === survol?.id);
    if (!poste) return null;
    const gravite = graviteParPoste[poste.id];
    const definition = gravite ? config.gravites[gravite] : undefined;
    const cumul = transformateursParPoste[poste.id];
    return {
      titre: poste.nom,
      pastille: definition?.couleur ?? palette.fondPoste,
      etat: config.types_postes[poste.type]?.libelle ?? poste.type,
      details: [
        `${poste.tension_kv} kV`,
        cumul ? `${cumul.nombre} transformateur${cumul.nombre > 1 ? 's' : ''}` : '',
      ]
        .filter(Boolean)
        .join(' · '),
      transit: null,
      alerte: definition ? `Contrainte ${definition.libelle.toLowerCase()}` : null,
    };
  });
  /** Position de l'info-bulle : à droite du pointeur, ou à gauche près du bord. */
  const positionInfobulle = $derived.by(() => {
    if (!survol) return { gauche: 0, haut: 0, decalage: '0 0' };
    const aGauche = survol.x > largeurSvg - 260;
    const enHaut = survol.y > hauteurSvg - 130;
    return {
      gauche: aGauche ? survol.x - 16 : survol.x + 16,
      haut: enHaut ? survol.y - 12 : survol.y + 16,
      decalage: `${aGauche ? '-100%' : '0'} ${enHaut ? '-100%' : '0'}`,
    };
  });

  function rang(gravite: string): number {
    return config.gravites[gravite]?.rang ?? 0;
  }

  function styleLigne(ligne: LigneTracee) {
    const nomEtat = etatParLigne.get(ligne.id)?.etat;
    const definition = nomEtat ? config.etats[nomEtat] : undefined;
    const styleEtatLigne = ajouts.has(ligne.id)
      ? {
          couleur: COULEUR_EVIDENCE,
          pointilles: definition?.en_service === false ? '2 6' : POINTILLES_AJOUT,
        }
      : nomEtat
        ? styleEtat(config, nomEtat, preferences.filtreDaltonisme)
        : { couleur: '#7b8aa0', pointilles: '3 6' };
    return {
      couleur: lisibleSurFond(styleEtatLigne.couleur, sombre),
      pointilles: styleEtatLigne.pointilles ?? undefined,
      epaisseur: config.niveaux_tension[String(ligne.tension_kv)]?.epaisseur ?? 3,
      libelle: definition?.libelle ?? 'État non renseigné',
      enService: definition?.en_service !== false,
    };
  }

  function remplissagePoste(posteId: string): string {
    const gravite = graviteParPoste[posteId];
    return (gravite && config.gravites[gravite]?.couleur) || palette.fondPoste;
  }

  function rayonPoste(poste: PostePositionne): number {
    return config.types_postes[poste.type]?.est_source ? RAYON_SOURCE_PX : RAYON_POSTE_PX;
  }

  /** Position du nom d'un poste, en pixels par rapport au poste. */
  function decalageNom(poste: PostePositionne): DecalageEtiquette {
    const place = decalages?.get(poste.id);
    if (place) return place;
    const position = etiquette({ ...poste, x: 0, y: 0 }, ECART_NOM_PX);
    return { dx: position.x, dy: position.y, ancre: position.ancre };
  }

  /** Ligne « TR · MVA » des transformateurs : sous le nom (ou au-dessus s'il est en haut). */
  function decalageTransformateurs(poste: PostePositionne): DecalageEtiquette {
    const nom = decalageNom(poste);
    return { ...nom, dy: nom.dy < 0 ? nom.dy - 13 : nom.dy + 13 };
  }

  /** Durée d'un cycle du flux animé : plus le transit est fort, plus le flux est rapide. */
  function dureeFlux(valeurMw: number): number {
    return Math.max(0.45, 2.4 - Math.min(Math.abs(valeurMw), 200) / 100);
  }

  function estSelectionne(type: Cible['type'], id: string): boolean {
    return selection?.type === type && selection.id === id;
  }

  function choisir(evenement: MouseEvent | KeyboardEvent, type: Cible['type'], id: string) {
    if (evenement.currentTarget instanceof Element) {
      lireElementAuClic(evenement.currentTarget);
    }
    evenement.stopPropagation();
    let point = { x: 0, y: 0 };
    if (evenement instanceof MouseEvent && evenement.clientX) {
      point = { x: evenement.clientX, y: evenement.clientY };
    } else if (evenement.currentTarget instanceof Element) {
      const rect = evenement.currentTarget.getBoundingClientRect();
      point = { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
    }
    onselection?.({ type, id, ...point });
  }

  function choisirEmplacement(evenement: MouseEvent | KeyboardEvent, id: string) {
    evenement.stopPropagation();
    onemplacement?.(id);
  }

  /** Clic sur la carte : convertit la position de la souris en coordonnées du schéma. */
  function surClicCarte(evenement: MouseEvent) {
    if (outil !== 'catastrophe' || !onfond || !groupe) return;
    const matrice = groupe.getScreenCTM();
    if (!matrice) return;
    const point = new DOMPoint(evenement.clientX, evenement.clientY).matrixTransform(
      matrice.inverse(),
    );
    onfond(point.x, point.y);
  }

  function auClavier(evenement: KeyboardEvent, type: Cible['type'], id: string) {
    if (evenement.key === 'Enter' || evenement.key === ' ') {
      evenement.preventDefault();
      choisir(evenement, type, id);
    }
  }

  function survoler(evenement: PointerEvent, type: Cible['type'], id: string) {
    if (evenement.pointerType === 'touch' || !conteneur) return;
    const rect = conteneur.getBoundingClientRect();
    survol = { type, id, x: evenement.clientX - rect.left, y: evenement.clientY - rect.top };
  }

  function quitter() {
    survol = null;
  }

  // Zoom (molette) et déplacement (glisser) gérés par d3-zoom sur l'élément SVG.
  $effect(() => {
    if (!svg) return;
    const surface = select(svg);
    const formatCompact = window.matchMedia('(max-width: 1050px)');
    const comportement = zoom<SVGSVGElement, unknown>()
      .scaleExtent([ZOOM_MIN, ZOOM_MAX])
      .clickDistance(TOLERANCE_CLIC_PX)
      .filter((e) => {
        if (formatCompact.matches && e.type === 'wheel' && !e.ctrlKey) return false;
        if (formatCompact.matches && e.type === 'touchstart' && e.touches.length < 2) return false;
        return (!e.ctrlKey || e.type === 'wheel') && !e.button;
      })
      .on('start', (evenement: D3ZoomEvent<SVGSVGElement, unknown>) => {
        if (evenement.sourceEvent?.type === 'mousedown') enDeplacement = true;
      })
      .on('zoom', (evenement: D3ZoomEvent<SVGSVGElement, unknown>) => {
        transformation = evenement.transform.toString();
        facteurZoom = evenement.transform.k;
      })
      .on('end', () => {
        enDeplacement = false;
      });
    controleZoom = comportement;
    surface.call(comportement);
    return () => {
      surface.on('.zoom', null);
      controleZoom = undefined;
      cancelAnimationFrame(animation);
    };
  });

  // Changement d'état d'une ligne (instant suivant, simulation) : bref éclair sur la carte.
  $effect(() => {
    const etatsLignes = etat?.lignes;
    if (!etatsLignes) return;
    untrack(() => {
      const changees = etatsLignes
        .filter((l) => {
          const avant = etatsPrecedents.get(l.ligne_id);
          return avant !== undefined && avant !== l.etat;
        })
        .map((l) => l.ligne_id);
      etatsPrecedents = new Map(etatsLignes.map((l) => [l.ligne_id, l.etat]));
      if (!changees.length) return;
      lignesChangees = new Set(changees);
      clearTimeout(minuterieEclair);
      minuterieEclair = setTimeout(() => (lignesChangees = new Set()), DUREE_ECLAIR_MS);
    });
    return () => clearTimeout(minuterieEclair);
  });

  // Taille réelle du SVG : sert à garder symboles et textes à taille constante à l'écran.
  $effect(() => {
    if (!svg) return;
    const observateur = new ResizeObserver(([entree]) => {
      largeurSvg = entree.contentRect.width;
      hauteurSvg = entree.contentRect.height;
    });
    observateur.observe(svg);
    return () => observateur.disconnect();
  });

  /** Anime le zoom jusqu'à une transformation cible (interpolation adoucie). */
  function animerVers(cible: { x: number; y: number; k: number }) {
    const element = svg;
    const comportement = controleZoom;
    if (!element || !comportement) return;
    cancelAnimationFrame(animation);
    const depart = zoomTransform(element);
    const debut = performance.now();
    const reduire = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const etape = (maintenant: number) => {
      const t = reduire ? 1 : Math.min(1, (maintenant - debut) / DUREE_ANIMATION_MS);
      const f = 1 - (1 - t) ** 3;
      const transformee = zoomIdentity
        .translate(depart.x + (cible.x - depart.x) * f, depart.y + (cible.y - depart.y) * f)
        .scale(depart.k + (cible.k - depart.k) * f);
      select(element).call(comportement.transform, transformee);
      if (t < 1) animation = requestAnimationFrame(etape);
    };
    animation = requestAnimationFrame(etape);
  }

  /** Zoom avant ou arrière, centré sur le milieu de la vue. */
  function ajusterZoom(facteur: number) {
    if (!svg) return;
    const actuel = zoomTransform(svg);
    const k = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, actuel.k * facteur));
    const reel = k / actuel.k;
    const cx = vue.x + vue.largeur / 2;
    const cy = vue.y + vue.hauteur / 2;
    animerVers({ k, x: cx - (cx - actuel.x) * reel, y: cy - (cy - actuel.y) * reel });
  }

  function recentrer() {
    animerVers({ x: 0, y: 0, k: 1 });
  }

  /** Amène un poste ou le milieu d'une ligne au centre de la vue, en zoomant si besoin. */
  function centrerSur(type: Cible['type'], id: string) {
    if (!svg) return;
    let point: { x: number; y: number } | null = null;
    if (type === 'poste') {
      const poste = postes.find((p) => p.id === id);
      if (poste) point = { x: poste.x, y: poste.y };
    } else {
      const ligne = lignes.find((l) => l.id === id);
      if (ligne) point = milieuOriente(ligne.trace);
    }
    if (!point) return;
    const k = Math.min(ZOOM_MAX, Math.max(zoomTransform(svg).k, ZOOM_FOCUS));
    const cx = vue.x + vue.largeur / 2;
    const cy = vue.y + vue.hauteur / 2;
    animerVers({ k, x: cx - k * point.x, y: cy - k * point.y });
  }

  // Recentrage demandé par un panneau ; une demande antérieure à l'affichage est ignorée.
  let focusTraite = untrack(() => focus?.numero ?? 0);
  $effect(() => {
    const demande = focus;
    if (!demande || demande.numero === focusTraite) return;
    focusTraite = demande.numero;
    untrack(() => centrerSur(demande.type, demande.id));
  });
</script>

<div class="carte-schema" bind:this={conteneur} class:sombre>
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
  <svg
    bind:this={svg}
    class="schema outil-{outil}"
    onclick={surClicCarte}
    viewBox="{vue.x} {vue.y} {vue.largeur} {vue.hauteur}"
    role="img"
    aria-label={titre ?? (fond ? 'Carte du réseau HTB en Corse' : 'Schéma du réseau')}
    font-family={preferences.dyslexie ? POLICE_DYSLEXIE : POLICE_CARTE}
  >
    <defs>
      <radialGradient
        id="{uid}-mer"
        gradientUnits="userSpaceOnUse"
        cx={vue.x + vue.largeur / 2}
        cy={vue.y + vue.hauteur * 0.45}
        r={Math.max(vue.largeur, vue.hauteur) * 0.9}
      >
        <stop offset="0" stop-color={palette.merCentre} />
        <stop offset="1" stop-color={palette.merBord} />
      </radialGradient>
      <pattern id="{uid}-points" width="22" height="22" patternUnits="userSpaceOnUse">
        <circle cx="11" cy="11" r="1" fill={palette.points} />
      </pattern>
    </defs>
    <!-- Fond (mer) : déborde du cadre pour couvrir tout l'élément, quel que soit son format. -->
    <rect
      x={vue.x - vue.largeur}
      y={vue.y - vue.hauteur}
      width={vue.largeur * 3}
      height={vue.hauteur * 3}
      fill="url(#{uid}-mer)"
    />
    <rect
      x={vue.x - vue.largeur}
      y={vue.y - vue.hauteur}
      width={vue.largeur * 3}
      height={vue.hauteur * 3}
      fill="url(#{uid}-points)"
      opacity="0.55"
      data-export="ignorer"
    />
    <g data-zoom transform={transformation} bind:this={groupe}>
      {#if couches.fond && fond}
        <g aria-hidden="true" pointer-events="none" stroke-linejoin="round">
          {#each polygones as d (d)}
            <!-- Lignes d'eau autour de la côte, puis ombre portée et terre. -->
            <path
              {d}
              fill="none"
              stroke={palette.vagueLointaine}
              stroke-width="26"
              vector-effect="non-scaling-stroke"
            />
            <path
              {d}
              fill="none"
              stroke={palette.vagueProche}
              stroke-width="11"
              vector-effect="non-scaling-stroke"
            />
            <path
              {d}
              transform="translate({unite * 2} {unite * 4})"
              fill={palette.ombreTerre}
              fill-opacity="0.55"
              fill-rule="evenodd"
            />
            <path
              {d}
              fill={palette.terre}
              fill-rule="evenodd"
              stroke={palette.cote}
              stroke-width="1.2"
              vector-effect="non-scaling-stroke"
            />
          {/each}
        </g>
      {:else if couches.fond && contour}
        <path
          d={contour}
          fill={palette.terre}
          stroke={palette.terre}
          stroke-width="150"
          stroke-linejoin="round"
        />
      {/if}

      {#each zones as zone (zone.id)}
        <circle
          cx={zone.x}
          cy={zone.y}
          r={zone.rayon}
          fill={zone.couleur}
          fill-opacity="0.16"
          stroke={zone.couleur}
          stroke-width="2.5"
          stroke-dasharray="10 6"
          vector-effect="non-scaling-stroke"
          pointer-events="none"
        />
        <circle
          cx={zone.x}
          cy={zone.y}
          r={zone.rayon}
          fill="none"
          stroke={zone.couleur}
          stroke-width="6"
          stroke-opacity="0.35"
          vector-effect="non-scaling-stroke"
          pointer-events="none"
          class="pulsation"
          data-export="ignorer"
        />
      {/each}
      {#if couches.hta && hta}
        <g aria-hidden="true" pointer-events="none" stroke-linecap="round">
          {#each tracesHta as { nature, d } (nature)}
            {@const style = hta.styles[nature]}
            <path
              {d}
              fill="none"
              stroke={style?.couleur ?? '#7d8b99'}
              stroke-opacity="0.55"
              stroke-width="0.8"
              stroke-dasharray={style?.pointilles ?? undefined}
            />
          {/each}
        </g>
      {/if}

      {#if couches.production && production}
        <g class="production">
          {#each production as commune (commune.commune)}
            <circle
              cx={commune.x}
              cy={commune.y}
              r={rayonProduction(commune.total_mw)}
              fill={commune.filieres[0]?.couleur ?? '#9aa5b1'}
              fill-opacity="0.55"
              stroke={palette.halo}
              stroke-width="1"
            >
              <title
                >{commune.commune} — {commune.total_mw.toLocaleString('fr-FR')} MW installés ({commune.installations}
                installation{commune.installations > 1 ? 's' : ''}) : {commune.filieres
                  .map((f) => `${f.libelle} ${f.mw.toLocaleString('fr-FR')} MW`)
                  .join(', ')}</title
              >
            </circle>
          {/each}
        </g>
      {/if}

      {#if couches.risques}
        {#each lignes as ligne (ligne.id)}
          {#if lignesCritiques.has(ligne.id)}
            <polyline
              class="pulsation"
              points={pointsSvg(ligne.trace)}
              fill="none"
              stroke={COULEUR_RISQUE}
              stroke-opacity="0.45"
              stroke-width={styleLigne(ligne).epaisseur + 12}
              vector-effect="non-scaling-stroke"
              stroke-linecap="round"
              stroke-linejoin="round"
              pointer-events="none"
            />
          {/if}
        {/each}
      {/if}

      {#if couches.lignes}
        {#each lignes as ligne (ligne.id)}
          {#if lignesChangees.has(ligne.id)}
            {@const style = styleLigne(ligne)}
            <polyline
              class="eclair"
              points={pointsSvg(ligne.trace)}
              fill="none"
              stroke={style.couleur}
              stroke-opacity="0"
              stroke-width={style.epaisseur + 18}
              vector-effect="non-scaling-stroke"
              stroke-linecap="round"
              stroke-linejoin="round"
              pointer-events="none"
              data-export="ignorer"
            />
          {/if}
        {/each}
        {#each lignes as ligne (ligne.id)}
          {@const style = styleLigne(ligne)}
          {@const points = pointsSvg(ligne.trace)}
          <g
            class="ligne"
            role="button"
            tabindex="0"
            aria-label="Ligne {ligne.nom} : {style.libelle}"
            onclick={(e) => choisir(e, 'ligne', ligne.id)}
            onkeydown={(e) => auClavier(e, 'ligne', ligne.id)}
            onpointerenter={(e) => survoler(e, 'ligne', ligne.id)}
            onpointermove={(e) => survoler(e, 'ligne', ligne.id)}
            onpointerleave={quitter}
          >
            {#if lignesEnEvidence.has(ligne.id)}
              <polyline
                {points}
                fill="none"
                stroke={COULEUR_EVIDENCE}
                stroke-opacity="0.45"
                stroke-width={style.epaisseur + 13}
                vector-effect="non-scaling-stroke"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            {/if}
            {#if estSelectionne('ligne', ligne.id)}
              <polyline
                {points}
                fill="none"
                stroke={COULEUR_SELECTION}
                stroke-opacity="0.55"
                stroke-width={style.epaisseur + 9}
                vector-effect="non-scaling-stroke"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            {/if}
            <polyline
              class="survol"
              {points}
              fill="none"
              stroke={COULEUR_SELECTION}
              stroke-opacity="0"
              stroke-width={style.epaisseur + 9}
              vector-effect="non-scaling-stroke"
              stroke-linecap="round"
              stroke-linejoin="round"
              data-export="ignorer"
            />
            <polyline
              {points}
              fill="none"
              stroke="transparent"
              stroke-width="18"
              vector-effect="non-scaling-stroke"
            />
            <polyline
              {points}
              fill="none"
              stroke={palette.lisere}
              stroke-opacity="0.9"
              stroke-width={style.epaisseur + 3}
              vector-effect="non-scaling-stroke"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <polyline
              {points}
              fill="none"
              stroke={style.couleur}
              stroke-width={style.epaisseur}
              vector-effect="non-scaling-stroke"
              stroke-dasharray={style.pointilles}
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </g>
        {/each}
      {/if}

      {#if couches.transits}
        {#each lignes as ligne (ligne.id)}
          {@const valeur = transitParLigne.get(ligne.id)}
          {#if valeur !== undefined && Math.abs(valeur) >= 0.05}
            {@const style = styleLigne(ligne)}
            {@const milieu = milieuOriente(ligne.trace)}
            {#if couches.lignes && style.enService}
              <!-- Flux animé : des points qui avancent dans le sens du transit. -->
              <polyline
                class="flux"
                style:animation-duration="{dureeFlux(valeur)}s"
                points={pointsSvg(valeur >= 0 ? ligne.trace : [...ligne.trace].reverse())}
                fill="none"
                stroke={palette.flux}
                stroke-opacity="0.95"
                stroke-width={Math.max(1.6, style.epaisseur - 1.2)}
                stroke-dasharray="0.1 11"
                stroke-linecap="round"
                vector-effect="non-scaling-stroke"
                pointer-events="none"
                data-export="ignorer"
              />
            {/if}
            <g
              transform="translate({milieu.x} {milieu.y}) rotate({valeur >= 0
                ? milieu.angle
                : milieu.angle + 180}) scale({unite})"
              pointer-events="none"
            >
              <path
                d="M-6,-5.5L6.5,0L-6,5.5Z"
                fill={palette.contourPoste}
                stroke={palette.halo}
                stroke-width="1.5"
              />
            </g>
            {#if facteurZoom >= ZOOM_VALEURS_TRANSIT || idSurvole === ligne.id || estSelectionne('ligne', ligne.id)}
              <g transform="translate({milieu.x} {milieu.y}) scale({unite})" pointer-events="none">
                <text
                  y="-10"
                  font-size={TAILLE_PETIT_TEXTE_PX}
                  font-weight="700"
                  text-anchor="middle"
                  fill={palette.encre}
                  stroke={palette.halo}
                  stroke-width="3.5"
                  stroke-linejoin="round"
                  paint-order="stroke">{Math.abs(valeur).toFixed(0)} MW</text
                >
              </g>
            {/if}
          {/if}
        {/each}
      {/if}

      {#if couches.postes}
        {#each postes as poste (poste.id)}
          {@const type = config.types_postes[poste.type]}
          {@const rayon = rayonPoste(poste)}
          {@const choisi = estSelectionne('poste', poste.id) || posteEnAttente === poste.id}
          <g
            class="poste"
            transform="translate({poste.x} {poste.y}) scale({unite})"
            role="button"
            tabindex="0"
            aria-label="Poste {poste.nom}"
            onclick={(e) => choisir(e, 'poste', poste.id)}
            onkeydown={(e) => auClavier(e, 'poste', poste.id)}
            onpointerenter={(e) => survoler(e, 'poste', poste.id)}
            onpointermove={(e) => survoler(e, 'poste', poste.id)}
            onpointerleave={quitter}
          >
            {#if choisi}
              <circle
                class="onde"
                r={rayon + 6}
                fill="none"
                stroke={COULEUR_SELECTION}
                stroke-width="2"
                data-export="ignorer"
              />
              <circle
                r={rayon + 6}
                fill={COULEUR_SELECTION}
                fill-opacity="0.14"
                stroke={COULEUR_SELECTION}
                stroke-width="2.5"
              />
            {/if}
            {#if ajouts.has(poste.id)}
              <circle
                r={rayon + 4}
                fill="none"
                stroke={COULEUR_EVIDENCE}
                stroke-width="2"
                stroke-dasharray="4 3"
              />
            {/if}
            <circle r={rayon + 7} fill="transparent" />
            <path
              class="symbole"
              d={cheminSymbole(type?.symbole ?? 'cercle', rayon)}
              fill={remplissagePoste(poste.id)}
              stroke={palette.contourPoste}
              stroke-width="2"
              stroke-linejoin="round"
            />
            {#if type?.est_source}
              <circle r="2.2" fill={palette.contourPoste} pointer-events="none" />
            {/if}
          </g>
        {/each}
      {/if}

      {#if couches.noms}
        {#each postes as poste (poste.id)}
          {@const decalage = decalageNom(poste)}
          {@const choisi = estSelectionne('poste', poste.id)}
          {@const centreNom = { x: decalage.dx, y: decalage.dy - TAILLE_NOM_PX * 0.35 }}
          {@const distance = Math.hypot(centreNom.x, centreNom.y)}
          <g transform="translate({poste.x} {poste.y}) scale({unite})" pointer-events="none">
            {#if distance > DISTANCE_TRAIT_RAPPEL_PX}
              <!-- Nom éloigné de son poste (pour éviter un chevauchement) : trait de rappel. -->
              <line
                x1={(centreNom.x / distance) * (rayonPoste(poste) + 3)}
                y1={(centreNom.y / distance) * (rayonPoste(poste) + 3)}
                x2={centreNom.x * (1 - 6 / distance)}
                y2={centreNom.y * (1 - 6 / distance)}
                stroke={palette.secondaire}
                stroke-opacity="0.55"
                stroke-width="1"
                stroke-dasharray="2 2"
              />
            {/if}
            <text
              x={decalage.dx}
              y={decalage.dy}
              text-anchor={decalage.ancre}
              font-size={TAILLE_NOM_PX}
              font-weight={choisi ? 750 : 620}
              fill={choisi ? COULEUR_SELECTION : palette.encre}
              stroke={palette.halo}
              stroke-width="3.5"
              stroke-linejoin="round"
              paint-order="stroke">{poste.nom}</text
            >
          </g>
        {/each}
      {/if}

      {#each emplacements as emplacement (emplacement.id)}
        {@const rayon = nomsEmplacements ? RAYON_POSTE_PX : RAYON_POSTE_PX * 0.6}
        <g
          class="emplacement"
          transform="translate({emplacement.x} {emplacement.y}) scale({unite})"
          role="button"
          tabindex="0"
          aria-label="Créer un poste à {emplacement.nom}"
          onclick={(e) => choisirEmplacement(e, emplacement.id)}
          onkeydown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              choisirEmplacement(e, emplacement.id);
            }
          }}
        >
          <circle r="11" fill="transparent" />
          <circle
            class="cercle-emplacement"
            r={rayon}
            fill={COULEUR_EVIDENCE}
            fill-opacity="0.25"
            stroke={COULEUR_EVIDENCE}
            stroke-opacity="0.75"
            stroke-width="1.8"
            stroke-dasharray="3 2.5"
          />
          <text
            class:nom-survol={!nomsEmplacements}
            y={-rayon - 6}
            text-anchor="middle"
            font-size={TAILLE_PETIT_TEXTE_PX}
            font-weight="600"
            fill={palette.encre}
            fill-opacity="0.75"
            stroke={palette.halo}
            stroke-width="3"
            stroke-linejoin="round"
            paint-order="stroke"
            pointer-events="none">{emplacement.nom}</text
          >
          <title>{emplacement.nom} — cliquer pour y créer un poste</title>
        </g>
      {/each}

      {#if couches.transformateurs}
        {#each postes as poste (poste.id)}
          {@const cumul = transformateursParPoste[poste.id]}
          {#if cumul}
            {@const decalage = decalageTransformateurs(poste)}
            <g transform="translate({poste.x} {poste.y}) scale({unite})" pointer-events="none">
              <text
                x={decalage.dx}
                y={decalage.dy}
                text-anchor={decalage.ancre}
                font-size={TAILLE_PETIT_TEXTE_PX}
                fill={palette.secondaire}
                stroke={palette.halo}
                stroke-width="3"
                stroke-linejoin="round"
                paint-order="stroke">{cumul.nombre} TR · {cumul.mva} MVA</text
              >
            </g>
          {/if}
        {/each}
      {/if}
    </g>
    {#if fond && couches.fond}
      <!-- Attribution du fond : affichée en HTML à l'écran, gardée dans l'export. -->
      <text
        class="attribution-export"
        x={vue.x + vue.largeur - 12}
        y={vue.y + vue.hauteur - 12}
        text-anchor="end"
        font-size="17"
        fill={palette.secondaire}>{fond.attribution}</text
      >
    {/if}
  </svg>

  <div class="commandes" role="group" aria-label="Zoom de la carte">
    <button
      type="button"
      aria-label="Agrandir la carte"
      title="Zoom avant"
      onclick={() => ajusterZoom(1.6)}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
    </button>
    <button
      type="button"
      aria-label="Réduire la carte"
      title="Zoom arrière"
      onclick={() => ajusterZoom(1 / 1.6)}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14" /></svg>
    </button>
    <button
      type="button"
      aria-label="Recentrer la carte"
      title="Recentrer (vue d'ensemble)"
      onclick={recentrer}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="3.2" />
        <path d="M12 2.5v4M12 17.5v4M2.5 12h4M17.5 12h4" />
      </svg>
    </button>
    {#if onagrandir}
      <button
        type="button"
        aria-label={agrandie ? 'Afficher les panneaux' : 'Agrandir la carte (masquer les panneaux)'}
        aria-pressed={agrandie}
        title={agrandie ? 'Afficher les panneaux' : 'Plein cadre : masquer les panneaux'}
        onclick={onagrandir}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path
            d={agrandie
              ? 'M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5'
              : 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5'}
          />
        </svg>
      </button>
    {/if}
  </div>

  {#if echelle || (fond && couches.fond)}
    <div class="pied-carte" aria-hidden="true">
      {#if echelle}
        <div class="echelle">
          <span class="nord" title="Nord">
            <svg viewBox="0 0 24 24"><path d="M12 3l5 16-5-3.5L7 19z" /></svg>
            N
          </span>
          <span class="regle" style:width="{echelle.pixels}px"></span>
          <span>{echelle.km} km</span>
        </div>
      {/if}
      {#if fond && couches.fond}
        <a class="attribution" href={fond.source} target="_blank" rel="noopener noreferrer"
          >{fond.attribution}</a
        >
      {/if}
    </div>
  {/if}

  {#if infobulle && survol}
    <div
      class="infobulle"
      style:left="{positionInfobulle.gauche}px"
      style:top="{positionInfobulle.haut}px"
      style:translate={positionInfobulle.decalage}
      role="tooltip"
    >
      <strong>{infobulle.titre}</strong>
      <span class="info-etat">
        <span class="puce" style:background={infobulle.pastille}></span>
        {infobulle.etat}
      </span>
      {#if infobulle.details}<span class="info-details">{infobulle.details}</span>{/if}
      {#if infobulle.transit}<span class="info-transit">⇢ {infobulle.transit}</span>{/if}
      {#if infobulle.alerte}<span class="info-alerte">⚠ {infobulle.alerte}</span>{/if}
      <span class="info-aide">Cliquer pour les détails</span>
    </div>
  {/if}
</div>

<style>
  .carte-schema {
    position: relative;
    width: 100%;
    height: 100%;
    min-height: 0;
    overflow: hidden;
  }
  .schema {
    display: block;
    width: 100%;
    height: 100%;
    cursor: grab;
    touch-action: none;
    user-select: none;
  }
  .schema:active {
    cursor: grabbing;
  }
  .attribution-export {
    display: none;
  }

  /* Commandes de zoom : groupe vertical posé sur la carte. */
  .commandes {
    position: absolute;
    right: 12px;
    bottom: 12px;
    z-index: 4;
    display: grid;
    overflow: hidden;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: 10px;
    box-shadow: var(--ombre-flottante);
  }
  .commandes button {
    width: 36px;
    height: 36px;
    padding: 0;
    border-radius: 0;
    background: transparent;
    color: var(--encre);
  }
  .commandes button + button {
    border-top: 1px solid var(--bordure);
  }
  .commandes button:hover {
    background: var(--accent-clair);
    color: var(--accent-texte);
  }
  .commandes button[aria-pressed='true'] {
    color: var(--edf-orange);
  }
  .commandes svg,
  .nord svg {
    width: 18px;
    height: 18px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  /* Échelle graphique, flèche du nord et attribution du fond. */
  .pied-carte {
    position: absolute;
    right: 60px;
    bottom: 10px;
    z-index: 3;
    display: grid;
    justify-items: end;
    gap: 3px;
    pointer-events: none;
  }
  .echelle {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 600;
    color: var(--encre);
    background: color-mix(in srgb, var(--surface) 86%, transparent);
    border: 1px solid var(--bordure);
    border-radius: 999px;
    backdrop-filter: blur(4px);
  }
  .nord {
    display: inline-flex;
    align-items: center;
    gap: 1px;
    font-weight: 800;
    color: var(--accent-texte);
  }
  .nord svg {
    width: 13px;
    height: 13px;
    fill: var(--edf-orange);
    stroke: var(--edf-orange);
    stroke-width: 1;
  }
  .regle {
    height: 6px;
    border: 1.5px solid var(--encre);
    border-top: 0;
  }
  .attribution {
    pointer-events: auto;
    font-size: 10px;
    color: var(--encre-secondaire);
    text-decoration: none;
  }
  .attribution:hover {
    text-decoration: underline;
  }

  /* Info-bulle de survol. */
  .infobulle {
    position: absolute;
    z-index: 6;
    display: grid;
    gap: 3px;
    min-width: 170px;
    max-width: 270px;
    padding: 9px 12px;
    pointer-events: none;
    font-size: 12px;
    color: var(--encre);
    background: color-mix(in srgb, var(--surface) 94%, transparent);
    border: 1px solid var(--bordure);
    border-radius: 10px;
    box-shadow: var(--ombre-flottante);
    backdrop-filter: blur(6px);
    animation: apparition 120ms ease-out;
  }
  .infobulle strong {
    font-size: 13px;
    color: var(--titre-panneau);
  }
  .info-etat {
    display: flex;
    align-items: center;
    gap: 6px;
    font-weight: 600;
  }
  .puce {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    border: 1.5px solid var(--bordure-forte);
  }
  .info-details,
  .info-aide {
    color: var(--encre-secondaire);
  }
  .info-aide {
    margin-top: 2px;
    font-size: 11px;
    font-style: italic;
  }
  .info-transit {
    color: var(--accent-texte);
    font-weight: 600;
  }
  .info-alerte {
    color: #9a6200;
    font-weight: 600;
  }
  .sombre .info-alerte {
    color: #ffcf66;
  }

  /* Interactions sur les ouvrages. */
  .ligne,
  .poste,
  .emplacement {
    cursor: pointer;
    outline: none;
  }
  .ligne:hover .survol,
  .ligne:focus-visible .survol {
    stroke-opacity: 0.32;
  }
  .symbole {
    transform-box: fill-box;
    transform-origin: center;
    transition: transform 140ms ease;
  }
  .poste:hover .symbole,
  .poste:focus-visible .symbole {
    transform: scale(1.35);
  }
  .onde {
    transform-box: fill-box;
    transform-origin: center;
    animation: onde 1.8s ease-out infinite;
  }
  @keyframes onde {
    from {
      transform: scale(0.85);
      opacity: 0.8;
    }
    to {
      transform: scale(1.9);
      opacity: 0;
    }
  }
  .pulsation {
    animation: pulsation 2s ease-in-out infinite;
  }
  .eclair {
    animation: eclair 1.6s ease-out forwards;
  }
  @keyframes eclair {
    0% {
      stroke-opacity: 0.9;
    }
    100% {
      stroke-opacity: 0;
    }
  }
  @keyframes pulsation {
    0%,
    100% {
      stroke-opacity: 0.22;
    }
    50% {
      stroke-opacity: 0.62;
    }
  }
  .flux {
    animation-name: flux;
    animation-timing-function: linear;
    animation-iteration-count: infinite;
  }
  @keyframes flux {
    to {
      stroke-dashoffset: -11.1;
    }
  }
  .outil-catastrophe {
    cursor: crosshair;
  }
  /* Avec l'outil catastrophe, un clic sur un ouvrage atteint la carte (pose de la zone). */
  .outil-catastrophe .ligne,
  .outil-catastrophe .poste {
    pointer-events: none;
  }
  .outil-couper .ligne,
  .outil-couper .poste,
  .outil-hors_tension .poste {
    cursor: crosshair;
  }
  .outil-ligne .poste {
    cursor: cell;
  }
  .outil-ligne .ligne,
  .outil-hors_tension .ligne,
  .outil-poste .ligne {
    cursor: not-allowed;
  }
  .emplacement:hover .cercle-emplacement {
    fill-opacity: 0.55;
  }
  .nom-survol {
    display: none;
  }
  .emplacement:hover .nom-survol,
  .emplacement:focus .nom-survol {
    display: inline;
  }
  @media (max-width: 1050px) {
    .schema {
      touch-action: pan-y;
    }
    .commandes button {
      width: 44px;
      height: 44px;
    }
    .pied-carte {
      right: 68px;
    }
  }
</style>
