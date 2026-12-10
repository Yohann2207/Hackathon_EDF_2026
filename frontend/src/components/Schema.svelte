<!--
  Schéma SVG du réseau : lignes colorées selon leur état, postes (symbole selon le type,
  remplissage selon la contrainte la plus grave), noms, transformateurs, transits fléchés
  et lignes critiques (risques N-1). Zoom et déplacement à la souris grâce à d3-zoom.
  Couleurs, motifs et épaisseurs viennent de la configuration (GET /api/config).
-->
<script lang="ts">
  import { select } from 'd3-selection';
  import { zoom, type D3ZoomEvent } from 'd3-zoom';
  import {
    cadre,
    cheminSymbole,
    etiquette,
    milieuOriente,
    pointsSvg,
    silhouette,
  } from '../lib/geometrie';
  import type {
    ConfigPublique,
    EtatReseau,
    LigneTracee,
    Poste,
    Reseau,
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
  }

  let {
    reseau,
    config,
    etat,
    couches,
    transits = null,
    lignesEnEvidence = new Set<string>(),
    selection = null,
    titre = 'Schéma du réseau',
    svg = $bindable(),
    onselection,
  }: Props = $props();

  const COULEUR_EVIDENCE = '#6a4ce2';
  const COULEUR_RISQUE = '#fbb315';
  const COULEUR_SELECTION = '#1f5fae';
  const RAYON_POSTE = 9;

  let transformation = $state('');

  const vue = $derived(cadre(reseau.postes));
  const contour = $derived(silhouette(reseau.postes));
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
    const nomEtat = etatParLigne.get(ligne.id)?.etat ?? config.etat_par_defaut;
    const definition = config.etats[nomEtat] ?? config.etats[config.etat_par_defaut];
    return {
      couleur: definition.style.couleur,
      pointilles: definition.style.pointilles ?? undefined,
      epaisseur: config.niveaux_tension[String(ligne.tension_kv)]?.epaisseur ?? 3,
      libelle: definition.libelle,
    };
  }

  function remplissagePoste(posteId: string): string {
    const gravite = graviteParPoste[posteId];
    return (gravite && config.gravites[gravite]?.couleur) || '#ffffff';
  }

  function positionTransformateurs(poste: Poste) {
    const position = etiquette(poste);
    return { ...position, y: poste.etiquette === 'haut' ? position.y - 15 : position.y + 15 };
  }

  function estSelectionne(type: Cible['type'], id: string): boolean {
    return selection?.type === type && selection.id === id;
  }

  function choisir(evenement: MouseEvent | KeyboardEvent, type: Cible['type'], id: string) {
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
    const comportement = zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.5, 12])
      .on('zoom', (evenement: D3ZoomEvent<SVGSVGElement, unknown>) => {
        transformation = evenement.transform.toString();
      });
    surface.call(comportement);
    return () => {
      surface.on('.zoom', null);
    };
  });
</script>

<svg
  bind:this={svg}
  class="schema"
  viewBox="{vue.x} {vue.y} {vue.largeur} {vue.hauteur}"
  role="img"
  aria-label={titre}
  font-family="system-ui, -apple-system, 'Segoe UI', sans-serif"
>
  <rect x={vue.x} y={vue.y} width={vue.largeur} height={vue.hauteur} fill="#fbfbfc" />
  <g data-zoom transform={transformation}>
    {#if couches.fond && contour}
      <path
        d={contour}
        fill="#eef2ea"
        stroke="#eef2ea"
        stroke-width="150"
        stroke-linejoin="round"
      />
    {/if}

    {#if couches.risques}
      {#each reseau.lignes as ligne (ligne.id)}
        {#if lignesCritiques.has(ligne.id)}
          <polyline
            points={pointsSvg(ligne.trace)}
            fill="none"
            stroke={COULEUR_RISQUE}
            stroke-opacity="0.45"
            stroke-width={styleLigne(ligne).epaisseur + 10}
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        {/if}
      {/each}
    {/if}

    {#if couches.lignes}
      {#each reseau.lignes as ligne (ligne.id)}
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
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          {/if}
          <polyline {points} fill="none" stroke="transparent" stroke-width="18" />
          <polyline
            {points}
            fill="none"
            stroke={style.couleur}
            stroke-width={style.epaisseur}
            stroke-dasharray={style.pointilles}
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <title>{ligne.nom} — {style.libelle}</title>
        </g>
      {/each}
    {/if}

    {#if couches.transits}
      {#each reseau.lignes as ligne (ligne.id)}
        {@const valeur = transitParLigne.get(ligne.id)}
        {#if valeur !== undefined && Math.abs(valeur) >= 0.05}
          {@const milieu = milieuOriente(ligne.trace)}
          <g
            transform="translate({milieu.x} {milieu.y}) rotate({valeur >= 0
              ? milieu.angle
              : milieu.angle + 180})"
            pointer-events="none"
          >
            <path d="M-6,-5L6,0L-6,5Z" fill="#1f2937" />
          </g>
          <text
            x={milieu.x}
            y={milieu.y - 9}
            font-size="11"
            text-anchor="middle"
            fill="#1f2937"
            stroke="#ffffff"
            stroke-width="3"
            paint-order="stroke"
            pointer-events="none">{Math.abs(valeur).toFixed(0)} MW</text
          >
        {/if}
      {/each}
    {/if}

    {#if couches.postes}
      {#each reseau.postes as poste (poste.id)}
        {@const type = config.types_postes[poste.type]}
        <g
          class="poste"
          transform="translate({poste.x} {poste.y})"
          role="button"
          tabindex="0"
          aria-label="Poste {poste.nom}"
          onclick={(e) => choisir(e, 'poste', poste.id)}
          onkeydown={(e) => auClavier(e, 'poste', poste.id)}
        >
          {#if estSelectionne('poste', poste.id)}
            <circle r={RAYON_POSTE + 7} fill="none" stroke={COULEUR_SELECTION} stroke-width="3" />
          {/if}
          <path
            d={cheminSymbole(type?.symbole ?? 'cercle', RAYON_POSTE)}
            fill={remplissagePoste(poste.id)}
            stroke="#1f2937"
            stroke-width="2"
          />
          <title>{poste.nom} — {type?.libelle ?? poste.type}</title>
        </g>
      {/each}
    {/if}

    {#if couches.noms}
      {#each reseau.postes as poste (poste.id)}
        {@const position = etiquette(poste)}
        <text
          x={position.x}
          y={position.y}
          text-anchor={position.ancre}
          font-size="13"
          font-weight="600"
          fill="#191919"
          stroke="#ffffff"
          stroke-width="4"
          paint-order="stroke"
          pointer-events="none">{poste.nom}</text
        >
      {/each}
    {/if}

    {#if couches.transformateurs}
      {#each reseau.postes as poste (poste.id)}
        {@const cumul = transformateursParPoste[poste.id]}
        {#if cumul}
          {@const position = positionTransformateurs(poste)}
          <text
            x={position.x}
            y={position.y}
            text-anchor={position.ancre}
            font-size="11"
            fill="#5c6370"
            stroke="#ffffff"
            stroke-width="3"
            paint-order="stroke"
            pointer-events="none">{cumul.nombre} TR · {cumul.mva} MVA</text
          >
        {/if}
      {/each}
    {/if}
  </g>
</svg>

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
  .ligne,
  .poste {
    cursor: pointer;
    outline: none;
  }
  .ligne:hover polyline:last-of-type {
    filter: brightness(1.25);
  }
  .poste:hover path {
    stroke-width: 3;
  }
</style>
