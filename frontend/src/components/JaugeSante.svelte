<!--
  Jauge de santé du réseau : demi-cercle coloré selon le niveau (bon / vigilance / critique),
  score de 0 à 100 au centre et liste de ce qui fait perdre des points. Le calcul est dans
  lib/sante.ts ; les pénalités et les seuils viennent de la configuration.
-->
<script lang="ts">
  import { calculerSante } from '../lib/sante';
  import type { EtatReseau, ParametresSanteReseau } from '../lib/types';

  interface Props {
    /** Situation au curseur (null tant qu'elle est en cours de chargement). */
    etat: EtatReseau | null;
    parametres: ParametresSanteReseau;
  }

  let { etat, parametres }: Props = $props();

  const sante = $derived(calculerSante(etat, parametres));

  const LIBELLES = {
    bon: 'Réseau en bonne santé',
    vigilance: 'Vigilance requise',
    critique: 'Situation critique',
  } as const;
  const COULEURS = { bon: '#1f8a4c', vigilance: '#d98a00', critique: '#b3261e' } as const;

  /** Demi-cercle de rayon 80 : longueur de l'arc = π × 80. */
  const RAYON = 80;
  const LONGUEUR_ARC = Math.PI * RAYON;
  const arc = `M ${100 - RAYON} 100 A ${RAYON} ${RAYON} 0 0 1 ${100 + RAYON} 100`;
  const remplissage = $derived(sante ? (sante.score / 100) * LONGUEUR_ARC : 0);
</script>

<section class="sante" aria-labelledby="titre-sante">
  <h3 id="titre-sante">Santé du réseau</h3>
  <div class="contenu-sante">
    <figure
      class="jauge"
      role="img"
      aria-label={sante
        ? `Santé du réseau : ${sante.score} sur 100, ${LIBELLES[sante.niveau]}`
        : 'Santé du réseau indisponible'}
    >
      <svg viewBox="0 0 200 112" aria-hidden="true">
        <path d={arc} class="fond" />
        {#if sante}
          <path
            d={arc}
            class="valeur"
            style:stroke={COULEURS[sante.niveau]}
            stroke-dasharray="{remplissage} {LONGUEUR_ARC}"
          />
        {/if}
      </svg>
      <figcaption>
        <span class="score" style:color={sante ? COULEURS[sante.niveau] : undefined}>
          {sante ? sante.score : '—'}
        </span>
        <small>/ 100</small>
      </figcaption>
    </figure>
    <div class="detail">
      {#if sante}
        <p class="niveau" style:color={COULEURS[sante.niveau]}>{LIBELLES[sante.niveau]}</p>
        {#if sante.facteurs.length}
          <ul>
            {#each sante.facteurs as facteur (facteur.libelle)}
              <li><span>{facteur.libelle}</span> <strong>−{facteur.points}</strong></li>
            {/each}
          </ul>
        {:else}
          <p class="discret">Aucune anomalie détectée à cet instant.</p>
        {/if}
      {:else}
        <p class="discret">Date hors couverture ou situation en cours de chargement.</p>
      {/if}
    </div>
  </div>
</section>

<style>
  .sante h3 {
    margin: 0 0 6px;
    font-size: 13px;
    font-weight: 650;
  }
  .contenu-sante {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px 24px;
  }
  .jauge {
    position: relative;
    width: 200px;
    margin: 0;
  }
  svg {
    display: block;
    width: 100%;
  }
  path {
    fill: none;
    stroke-width: 16;
    stroke-linecap: round;
  }
  .fond {
    stroke: var(--bordure);
  }
  .valeur {
    transition:
      stroke-dasharray 0.5s ease,
      stroke 0.5s ease;
  }
  figcaption {
    position: absolute;
    inset-inline: 0;
    bottom: 2px;
    text-align: center;
  }
  .score {
    font-size: 40px;
    font-weight: 750;
    line-height: 1;
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.04em;
  }
  small {
    color: var(--encre-secondaire);
  }
  .detail {
    min-width: 200px;
    flex: 1;
  }
  .niveau {
    margin: 0 0 6px;
    font-size: 17px;
    font-weight: 700;
  }
  ul {
    display: grid;
    gap: 3px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    max-width: 320px;
    padding-bottom: 2px;
    border-bottom: 1px dashed var(--bordure);
  }
  li strong {
    color: #b3261e;
    font-variant-numeric: tabular-nums;
  }
</style>
