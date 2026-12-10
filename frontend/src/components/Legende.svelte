<!--
  Légende : états des lignes (couleur ET motif de tirets), types de postes (symbole),
  niveaux de gravité (icône, libellé et couleur) et repères du schéma.
-->
<script lang="ts">
  import { preferences } from '../lib/accessibilite.svelte';
  import { encreSur, iconeGravite, styleEtat } from '../lib/couleurs';
  import { cheminSymbole } from '../lib/geometrie';
  import type { ConfigPublique } from '../lib/types';

  let { config }: { config: ConfigPublique } = $props();

  const gravites = $derived(Object.values(config.gravites).sort((a, b) => b.rang - a.rang));
</script>

<section>
  <h2>Légende</h2>
  <ul>
    {#each Object.entries(config.etats) as [cle, etat] (cle)}
      {@const style = styleEtat(config, cle, preferences.filtreDaltonisme)}
      <li title={etat.description}>
        <svg width="36" height="12" aria-hidden="true">
          <line
            x1="2"
            y1="6"
            x2="34"
            y2="6"
            stroke={style.couleur}
            stroke-width="3"
            stroke-dasharray={style.pointilles ?? undefined}
            stroke-linecap="round"
          />
        </svg>
        {etat.libelle}
      </li>
    {/each}
    {#each Object.entries(config.types_postes) as [cle, type] (cle)}
      <li>
        <svg width="36" height="20" aria-hidden="true">
          <path
            transform="translate(18 10)"
            d={cheminSymbole(type.symbole, 6)}
            fill="#ffffff"
            stroke="#1f2937"
            stroke-width="1.5"
          />
        </svg>
        {type.libelle}
      </li>
    {/each}
    <li>
      <svg width="36" height="12" aria-hidden="true">
        <line
          x1="2"
          y1="6"
          x2="34"
          y2="6"
          stroke="#fbb315"
          stroke-opacity="0.45"
          stroke-width="10"
          stroke-linecap="round"
        />
      </svg>
      Ligne critique (risque N-1)
    </li>
  </ul>
  <div class="gravites">
    {#each gravites as gravite (gravite.libelle)}
      <span
        class="pastille"
        style:background={gravite.couleur}
        style:color={encreSur(gravite.couleur)}
      >
        {iconeGravite(gravite.rang)}
        {gravite.libelle}
      </span>
    {/each}
  </div>
  <p class="discret">Un poste prend la couleur de sa contrainte la plus grave.</p>
</section>

<style>
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 4px;
  }
  li {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .gravites {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    margin-top: 8px;
  }
</style>
