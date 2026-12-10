<!--
  Schéma SVG du réseau : lignes colorées selon leur état, postes (symbole selon le type,
  remplissage selon la contrainte la plus grave), noms, transformateurs, transits fléchés
  et lignes critiques (risques N-1). Zoom et déplacement à la souris grâce à d3-zoom.
  En simulation, les ouvrages ajoutés sont dessinés en violet pointillé, et les emplacements
  où l'on peut créer un poste apparaissent en transparence (outil « ajouter un poste »).
  Couleurs, motifs et épaisseurs viennent de la configuration (GET /api/config).
-->
<script lang="ts">
  import { select } from 'd3-selection';
  import { zoom, zoomIdentity, type D3ZoomEvent, type ZoomBehavior } from 'd3-zoom';
  import { lireElementAuClic, preferences } from '../lib/accessibilite.svelte';
  import { styleEtat } from '../lib/couleurs';
  import {
    anneauSvg,
    cadre,
    cheminSymbole,
    estPositionne,
    etiquette,
    etiquettesCarte,
    milieuOriente,
    pointsSvg,
    silhouette,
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
  }: Props = $props();

  const COULEUR_EVIDENCE = '#6a4ce2';
  const COULEUR_RISQUE = '#fbb315';
  const COULEUR_SELECTION = '#0059CF';
  /** Au-delà, les noms des emplacements ne s'affichent qu'au survol (lisibilité). */
  const MAX_NOMS_EMPLACEMENTS = 25;
  const POINTILLES_AJOUT = '10 5';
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
  const RAYON_POSTE = 9;
  const TAILLE_NOM_GEOGRAPHIQUE = 18;
  /**
   * Déplacement (pixels) toléré entre l'appui et le relâchement pour compter un clic.
   * Par défaut, d3-zoom vaut 0 : le moindre tremblement de la souris transformait le clic
   * en glisser, et le clic sur une ligne ou un poste était ignoré.
   */
  const TOLERANCE_CLIC_PX = 6;

  let transformation = $state('');
  let groupe = $state<SVGGElement | undefined>();
  let facteurZoom = $state(1);
  const echelleContreZoom = $derived(1 / facteurZoom);
  let controleZoom: ZoomBehavior<SVGSVGElement, unknown> | undefined;

  const fondSchema = $derived(preferences.theme === 'sombre' ? '#1b232c' : '#eaf5fb');
  const fondGeographique = $derived(preferences.theme === 'sombre' ? '#26363d' : '#f3f5eb');
  const encreSchema = $derived(preferences.theme === 'sombre' ? '#edf2f7' : '#1f2937');
  const contourTexte = $derived(preferences.theme === 'sombre' ? '#1b232c' : '#ffffff');

  const postes = $derived(reseau.postes.filter(estPositionne));
  const nomsEmplacements = $derived(emplacements.length <= MAX_NOMS_EMPLACEMENTS);
  const rayonEmplacement = $derived(nomsEmplacements ? RAYON_POSTE : RAYON_POSTE * 0.6);
  const lignes = $derived(reseau.lignes.filter((ligne) => ligne.trace.length >= 2));
  const fond = $derived(reseau.fond_carte);
  const vue = $derived(
    cadre([...postes.map(({ x, y }): Point => [x, y]), ...(fond?.polygones.flat(2) ?? [])]),
  );
  const polygones = $derived(fond?.polygones.map((p) => p.map(anneauSvg).join(' ')) ?? []);
  const contour = $derived(fond ? '' : silhouette(postes));
  const etiquettes = $derived(fond ? etiquettesCarte(postes, TAILLE_NOM_GEOGRAPHIQUE) : null);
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
        : { couleur: '#697884', pointilles: '3 6' };
    return {
      couleur: styleEtatLigne.couleur,
      pointilles: styleEtatLigne.pointilles ?? undefined,
      epaisseur: config.niveaux_tension[String(ligne.tension_kv)]?.epaisseur ?? 3,
      libelle: definition?.libelle ?? 'État non renseigné',
    };
  }

  function remplissagePoste(posteId: string): string {
    const gravite = graviteParPoste[posteId];
    return (gravite && config.gravites[gravite]?.couleur) || '#ffffff';
  }

  function positionTransformateurs(poste: PostePositionne) {
    const position = etiquette(poste);
    return { ...position, y: poste.etiquette === 'haut' ? position.y - 15 : position.y + 15 };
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

  // Zoom (molette) et déplacement (glisser) gérés par d3-zoom sur l'élément SVG.
  $effect(() => {
    if (!svg) return;
    const surface = select(svg);
    const formatCompact = window.matchMedia('(max-width: 1050px)');
    const comportement = zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.5, 24])
      .clickDistance(TOLERANCE_CLIC_PX)
      .filter((e) => {
        if (formatCompact.matches && e.type === 'wheel' && !e.ctrlKey) return false;
        if (formatCompact.matches && e.type === 'touchstart' && e.touches.length < 2) return false;
        return (!e.ctrlKey || e.type === 'wheel') && !e.button;
      })
      .on('zoom', (evenement: D3ZoomEvent<SVGSVGElement, unknown>) => {
        transformation = evenement.transform.toString();
        facteurZoom = evenement.transform.k;
      });
    controleZoom = comportement;
    surface.call(comportement);
    return () => {
      surface.on('.zoom', null);
      controleZoom = undefined;
    };
  });

  function ajusterZoom(facteur: number) {
    if (svg && controleZoom) select(svg).call(controleZoom.scaleBy, facteur);
  }

  function recentrer() {
    if (svg && controleZoom) select(svg).call(controleZoom.transform, zoomIdentity);
  }
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
<svg
  bind:this={svg}
  class="schema outil-{outil}"
  onclick={surClicCarte}
  style:background={fondSchema}
  viewBox="{vue.x} {vue.y} {vue.largeur} {vue.hauteur}"
  role="img"
  aria-label={titre ?? (fond ? 'Carte du réseau HTB en Corse' : 'Schéma du réseau')}
  font-family="inherit"
>
  <rect x={vue.x} y={vue.y} width={vue.largeur} height={vue.hauteur} fill={fondSchema} />
  <g data-zoom transform={transformation} bind:this={groupe}>
    {#if couches.fond && fond}
      <g aria-hidden="true" pointer-events="none">
        {#each polygones as d (d)}
          <path
            {d}
            fill={fondGeographique}
            fill-rule="evenodd"
            stroke={preferences.theme === 'sombre' ? '#71858a' : '#001b75'}
            stroke-width="1.5"
            vector-effect="non-scaling-stroke"
          />
        {/each}
      </g>
    {:else if couches.fond && contour}
      <path
        d={contour}
        fill={fondGeographique}
        stroke={fondGeographique}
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
        fill-opacity="0.18"
        stroke={zone.couleur}
        stroke-width="3"
        stroke-dasharray="10 6"
        pointer-events="none"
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
            stroke={contourTexte}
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
            points={pointsSvg(ligne.trace)}
            fill="none"
            stroke={COULEUR_RISQUE}
            stroke-opacity="0.45"
            stroke-width={styleLigne(ligne).epaisseur + 10}
            vector-effect="non-scaling-stroke"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        {/if}
      {/each}
    {/if}

    {#if couches.lignes}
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
        >
          {#if lignesEnEvidence.has(ligne.id)}
            <polyline
              {points}
              fill="none"
              stroke={COULEUR_EVIDENCE}
              stroke-opacity="0.5"
              stroke-width={style.epaisseur + 12}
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
              stroke-opacity="0.6"
              stroke-width={style.epaisseur + 7}
              vector-effect="non-scaling-stroke"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          {/if}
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
            stroke={style.couleur}
            stroke-width={style.epaisseur}
            vector-effect="non-scaling-stroke"
            stroke-dasharray={style.pointilles}
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <title>{ligne.nom} — {style.libelle}</title>
        </g>
      {/each}
    {/if}

    {#if couches.transits}
      {#each lignes as ligne (ligne.id)}
        {@const valeur = transitParLigne.get(ligne.id)}
        {#if valeur !== undefined && Math.abs(valeur) >= 0.05}
          {@const milieu = milieuOriente(ligne.trace)}
          <g
            transform="translate({milieu.x} {milieu.y}) rotate({valeur >= 0
              ? milieu.angle
              : milieu.angle + 180}) scale({echelleContreZoom})"
            pointer-events="none"
          >
            <path d="M-6,-5L6,0L-6,5Z" fill={encreSchema} />
          </g>
          <g
            transform="translate({milieu.x} {milieu.y}) scale({echelleContreZoom})"
            pointer-events="none"
          >
            <text
              y="-9"
              font-size="11"
              text-anchor="middle"
              fill={encreSchema}
              stroke={contourTexte}
              stroke-width="3"
              paint-order="stroke">{Math.abs(valeur).toFixed(0)} MW</text
            >
          </g>
        {/if}
      {/each}
    {/if}

    {#if couches.postes}
      {#each postes as poste (poste.id)}
        {@const type = config.types_postes[poste.type]}
        <g
          class="poste"
          transform="translate({poste.x} {poste.y}) scale({echelleContreZoom})"
          role="button"
          tabindex="0"
          aria-label="Poste {poste.nom}"
          onclick={(e) => choisir(e, 'poste', poste.id)}
          onkeydown={(e) => auClavier(e, 'poste', poste.id)}
        >
          {#if estSelectionne('poste', poste.id) || posteEnAttente === poste.id}
            <circle r={RAYON_POSTE + 7} fill="none" stroke={COULEUR_SELECTION} stroke-width="3" />
          {/if}
          {#if ajouts.has(poste.id)}
            <circle
              r={RAYON_POSTE + 4}
              fill="none"
              stroke={COULEUR_EVIDENCE}
              stroke-width="2"
              stroke-dasharray="4 3"
            />
          {/if}
          <path
            d={cheminSymbole(type?.symbole ?? 'cercle', RAYON_POSTE)}
            fill={remplissagePoste(poste.id)}
            stroke={encreSchema}
            stroke-width="2"
          />
          <title>{poste.nom} — {type?.libelle ?? poste.type}</title>
        </g>
      {/each}
    {/if}

    {#if couches.noms}
      {#each postes as poste (poste.id)}
        {@const position = etiquettes?.get(poste.id) ?? etiquette(poste)}
        <text
          x={position.x}
          y={position.y}
          transform="translate({position.x} {position.y}) scale({echelleContreZoom}) translate({-position.x} {-position.y})"
          text-anchor={position.ancre}
          font-size={fond ? TAILLE_NOM_GEOGRAPHIQUE : 13}
          font-weight="600"
          fill={encreSchema}
          stroke={contourTexte}
          stroke-width="4"
          paint-order="stroke"
          pointer-events="none">{poste.nom}</text
        >
      {/each}
    {/if}

    {#each emplacements as emplacement (emplacement.id)}
      <g
        class="emplacement"
        transform="translate({emplacement.x} {emplacement.y}) scale({echelleContreZoom})"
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
        <circle r="14" fill="transparent" />
        <circle
          r={rayonEmplacement}
          fill={COULEUR_EVIDENCE}
          fill-opacity="0.25"
          stroke={COULEUR_EVIDENCE}
          stroke-opacity="0.7"
          stroke-width="2"
          stroke-dasharray="3 3"
        />
        <text
          class:nom-survol={!nomsEmplacements}
          y={-rayonEmplacement - 6}
          text-anchor="middle"
          font-size={fond ? 15 : 12}
          fill={encreSchema}
          fill-opacity="0.65"
          stroke={contourTexte}
          stroke-width="3"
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
          {@const position = positionTransformateurs(poste)}
          <text
            x={position.x}
            y={position.y}
            transform="translate({position.x} {position.y}) scale({echelleContreZoom}) translate({-position.x} {-position.y})"
            text-anchor={position.ancre}
            font-size="11"
            fill={preferences.theme === 'sombre' ? '#b0bdca' : '#5c6370'}
            stroke={contourTexte}
            stroke-width="3"
            paint-order="stroke"
            pointer-events="none">{cumul.nombre} TR · {cumul.mva} MVA</text
          >
        {/if}
      {/each}
    {/if}
  </g>
  {#if fond && couches.fond}
    <a href={fond.source} target="_blank" rel="noopener noreferrer">
      <text
        x={vue.x + vue.largeur - 12}
        y={vue.y + vue.hauteur - 12}
        text-anchor="end"
        font-size="17"
        fill={preferences.theme === 'sombre' ? '#b0bdca' : '#355562'}>{fond.attribution}</text
      >
    </a>
  {/if}
</svg>

<div class="zoom" role="group" aria-label="Zoom de la carte">
  <button type="button" aria-label="Agrandir la carte" onclick={() => ajusterZoom(1.4)}>+</button>
  <button type="button" aria-label="Réduire la carte" onclick={() => ajusterZoom(1 / 1.4)}>−</button
  >
  <button type="button" aria-label="Recentrer la carte" onclick={recentrer}>⟲</button>
</div>

<style>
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
  .zoom {
    position: absolute;
    right: 10px;
    bottom: 30px;
    display: grid;
    gap: 4px;
  }
  .zoom button {
    width: 36px;
    height: 36px;
    padding: 0;
    font-size: 19px;
    line-height: 1;
    box-shadow: 0 1px 5px rgb(0 0 0 / 0.13);
  }
  @media (max-width: 1050px) {
    .schema {
      touch-action: pan-y;
    }
    .zoom button {
      width: 44px;
      height: 44px;
    }
  }
  .ligne,
  .poste,
  .emplacement {
    cursor: pointer;
    outline: none;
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
  .emplacement:hover circle:last-of-type {
    fill-opacity: 0.55;
  }
  .nom-survol {
    display: none;
  }
  .emplacement:hover .nom-survol,
  .emplacement:focus .nom-survol {
    display: inline;
  }
  .ligne:hover polyline:last-of-type {
    filter: brightness(1.25);
  }
  .poste:hover path {
    stroke-width: 3;
  }
</style>
