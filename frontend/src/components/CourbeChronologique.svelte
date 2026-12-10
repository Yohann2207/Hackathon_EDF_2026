<script lang="ts">
  import {
    dateCourte,
    dateHeure,
    HEURE_MS,
    nombreDecimal,
    positionTemporelle,
    type IntervalleTemps,
    type PointCourbe,
  } from '../lib/visualisation';

  interface Props {
    titre: string;
    description: string;
    unite: string;
    couleur: string;
    points: PointCourbe[];
    valeur: number | null;
    intervalle: IntervalleTemps;
    instant: number;
    choisirInstant: (instant: number) => void;
  }

  let {
    titre,
    description,
    unite,
    couleur,
    points,
    valeur,
    intervalle,
    instant,
    choisirInstant,
  }: Props = $props();
  const LARGEUR = 1000;
  const HAUTEUR = 72;
  const MARGE = 5;

  const echelle = $derived.by(() => {
    const valeurs = points.flatMap(({ valeur }) => (valeur === null ? [] : [valeur]));
    if (!valeurs.length) return null;
    const minimum = Math.min(...valeurs);
    const maximum = Math.max(...valeurs);
    const etendue = maximum - minimum || Math.max(1, Math.abs(maximum) * 0.1);
    const marge = etendue * 0.08;
    return {
      bas: minimum >= 0 ? Math.max(0, minimum - marge) : minimum - marge,
      haut: maximum + marge,
    };
  });
  const position = $derived(positionTemporelle(instant, intervalle));
  const chemin = $derived.by(() => {
    if (!echelle) return '';
    const indice = points.findIndex((point) => point.instant >= instant);
    // Sur une longue période, le curseur peut tomber entre deux échantillons.
    const trace =
      indice >= 0 && points[indice].instant > instant
        ? [...points.slice(0, indice), { instant, valeur }, ...points.slice(indice)]
        : points;
    let reprendre = true;
    const segments = [];
    for (const point of trace) {
      if (point.valeur === null) {
        reprendre = true;
        continue;
      }
      const x = positionTemporelle(point.instant, intervalle) * LARGEUR;
      segments.push(
        `${reprendre ? 'M' : 'L'}${x.toFixed(2)},${ordonnee(point.valeur, echelle).toFixed(2)}`,
      );
      reprendre = false;
    }
    return segments.join(' ');
  });
  const valeurLisible = $derived(
    valeur !== null ? `${nombreDecimal.format(valeur)} ${unite}` : '—',
  );

  function ordonnee(valeur: number, { bas, haut }: { bas: number; haut: number }): number {
    const fraction = Math.max(0, Math.min(1, (valeur - bas) / (haut - bas)));
    return HAUTEUR - MARGE - fraction * (HAUTEUR - 2 * MARGE);
  }

  function surClic(evenement: MouseEvent & { currentTarget: HTMLButtonElement }) {
    if (!evenement.detail) return;
    const limites = evenement.currentTarget.getBoundingClientRect();
    const fraction = (evenement.clientX - limites.left) / limites.width;
    choisirInstant(intervalle.debut + fraction * (intervalle.fin - intervalle.debut));
  }

  function surClavier(evenement: KeyboardEvent) {
    let cible: number;
    switch (evenement.key) {
      case 'ArrowLeft':
        cible = instant - HEURE_MS;
        break;
      case 'ArrowRight':
        cible = instant + HEURE_MS;
        break;
      case 'Home':
        cible = intervalle.debut;
        break;
      case 'End':
        cible = intervalle.fin - HEURE_MS;
        break;
      default:
        return;
    }
    evenement.preventDefault();
    choisirInstant(cible);
  }
</script>

<section class="courbe" aria-label={titre}>
  <div class="ligne-titre">
    <h4>{titre} <span class="discret">{description}</span></h4>
    <output title={dateHeure.format(instant)}>{valeurLisible}</output>
  </div>
  <div class="graphique">
    <div class="graduations discret" aria-hidden="true">
      {#if echelle}
        <span>{nombreDecimal.format(echelle.haut)}</span>
        <span>{nombreDecimal.format(echelle.bas)}</span>
      {/if}
    </div>
    <button
      type="button"
      class="trace"
      aria-label={`Curseur sur la courbe ${titre} · ${dateHeure.format(instant)} · ${valeurLisible}`}
      title="Cliquer pour déplacer le curseur. Les flèches du clavier déplacent le curseur d’une heure."
      onclick={surClic}
      onkeydown={surClavier}
    >
      {#if chemin}
        <svg viewBox="0 0 {LARGEUR} {HAUTEUR}" preserveAspectRatio="none" aria-hidden="true">
          <path
            d={chemin}
            fill="none"
            stroke={couleur}
            stroke-width="2"
            stroke-linejoin="round"
            stroke-linecap="round"
            vector-effect="non-scaling-stroke"
          />
        </svg>
      {:else}
        <span class="vide discret">Aucune valeur sur la période</span>
      {/if}
      <span class="curseur" style:left="{position * 100}%" aria-hidden="true"></span>
      {#if valeur !== null && echelle}
        <span
          class="point"
          style:left="{position * 100}%"
          style:top="{(ordonnee(valeur, echelle) / HAUTEUR) * 100}%"
          style:background={couleur}
          aria-hidden="true"
        ></span>
      {/if}
    </button>
    <div class="dates discret" aria-hidden="true">
      <span>{dateCourte.format(intervalle.debut)}</span>
      <span>{dateCourte.format(intervalle.fin - HEURE_MS)}</span>
    </div>
  </div>
</section>

<style>
  .courbe {
    min-width: 0;
  }
  .ligne-titre {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 4px;
  }
  h4 {
    margin: 0;
    font-size: 13px;
    color: var(--texte-titre-secondaire);
  }
  h4 span {
    margin-left: 6px;
    font-weight: 400;
  }
  output {
    color: var(--texte-valeur);
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .graphique {
    display: grid;
    grid-template-columns: var(--largeur-graduations, 3.2rem) minmax(0, 1fr);
    column-gap: 6px;
  }
  .graduations {
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    padding-block: 0;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .trace {
    position: relative;
    display: grid;
    place-items: center;
    width: 100%;
    height: 74px;
    padding: 0;
    border: 0;
    border-block: 1px solid var(--bordure);
    border-radius: 0;
    background: linear-gradient(transparent 49%, var(--bordure) 50%, transparent 51%);
    cursor: crosshair;
  }
  .trace:hover {
    background-color: var(--surface-2);
  }
  svg {
    display: block;
    width: 100%;
    height: 100%;
  }
  .curseur,
  .point {
    position: absolute;
    pointer-events: none;
  }
  .curseur {
    inset-block: 0;
    width: 2px;
    background: var(--accent);
    opacity: 0.7;
  }
  .point {
    width: 8px;
    height: 8px;
    border: 1px solid white;
    border-radius: 50%;
    transform: translate(-50%, -50%);
  }
  .dates {
    grid-column: 2;
    display: flex;
    justify-content: space-between;
    margin-top: 2px;
  }
</style>
