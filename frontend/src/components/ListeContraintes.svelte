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
    grid-template-columns: auto 1fr;
    gap: 8px;
    align-items: start;
    width: 100%;
    text-align: left;
    border: 1px solid var(--bordure);
    background: #ffffff;
    color: var(--encre);
    padding: 6px 8px;
  }
  .contrainte:hover {
    border-color: var(--bordure);
    background: #ffffff;
    color: var(--encre);
  }
  .contrainte:disabled {
    cursor: default;
    color: inherit;
    opacity: 1;
  }
  .message {
    line-height: 1.35;
  }
</style>
