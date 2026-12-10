<!--
  Liste de contraintes. Chaque gravité est rendue par une icône, un libellé et une couleur :
  l'information ne repose jamais sur la couleur seule.
-->
<script lang="ts">
  import { encreSur, iconeGravite } from '../lib/couleurs';
  import type { ConfigPublique, Contrainte } from '../lib/types';

  interface Props {
    contraintes: Contrainte[];
    config: ConfigPublique;
    vide?: string;
    /** Préfixe affiché devant chaque contrainte (ex. « + » ou « − » en comparaison). */
    marque?: string;
    onchoisir?: (contrainte: Contrainte, evenement: MouseEvent) => void;
  }

  let {
    contraintes,
    config,
    vide = 'Aucune contrainte.',
    marque = '',
    onchoisir,
  }: Props = $props();

  function gravite(cle: string) {
    return config.gravites[cle] ?? { libelle: cle, couleur: '#9aa1ab', rang: 0 };
  }
</script>

{#if contraintes.length === 0}
  <p class="discret">{vide}</p>
{:else}
  <ul>
    {#each contraintes as contrainte (contrainte.id)}
      {@const niveau = gravite(contrainte.gravite)}
      <li>
        <button
          class="contrainte"
          style:--gravite={niveau.couleur}
          disabled={!onchoisir}
          onclick={(e) => onchoisir?.(contrainte, e)}
          title={config.types_contraintes[contrainte.type]?.libelle ?? contrainte.type}
        >
          <span
            class="pastille"
            style:background={niveau.couleur}
            style:color={encreSur(niveau.couleur)}
          >
            {marque}{iconeGravite(niveau.rang)}
            {niveau.libelle}
          </span>
          <span class="message">{contrainte.message}</span>
        </button>
      </li>
    {/each}
  </ul>
{/if}

<style>
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 6px;
  }
  .contrainte {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: start;
    gap: 5px;
    align-items: start;
    width: 100%;
    text-align: left;
    font-weight: 400;
    border: 1px solid var(--bordure);
    border-left: 3px solid var(--gravite);
    background: var(--surface);
    color: var(--encre);
    padding: 8px 10px;
    border-radius: var(--rayon-moyen);
  }
  .contrainte:hover:not(:disabled) {
    border-color: var(--bordure-forte);
    border-left-color: var(--gravite);
    background: var(--surface-2);
    color: var(--encre);
    box-shadow: var(--ombre-douce);
  }
  .contrainte:disabled {
    cursor: default;
    color: inherit;
    opacity: 1;
  }
  .pastille {
    font-size: 11px;
  }
  .message {
    line-height: 1.4;
    font-size: 13px;
  }
</style>
