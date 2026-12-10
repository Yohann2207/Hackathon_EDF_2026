<!--
  Légende : états des lignes (couleur ET motif de tirets), niveaux de tension (épaisseur),
  types de postes (symbole), niveaux de gravité (icône, libellé et couleur) et repères du
  schéma. Les échantillons reprennent le rendu de la carte (liseré clair, mêmes épaisseurs).
-->
<script lang="ts">
  import { preferences } from '../lib/accessibilite.svelte';
  import { encreSur, iconeGravite, lisibleSurFond, styleEtat } from '../lib/couleurs';
  import { cheminSymbole } from '../lib/geometrie';
  import type { ConfigPublique } from '../lib/types';

  let { config }: { config: ConfigPublique } = $props();

  const sombre = $derived(preferences.theme === 'sombre');
  const encre = $derived(sombre ? '#e7edfa' : '#001a70');
  const fondSymbole = $derived(sombre ? '#111b33' : '#ffffff');
  const lisere = $derived(sombre ? '#0b1430' : '#ffffff');
  const gravites = $derived(Object.values(config.gravites).sort((a, b) => b.rang - a.rang));
  const tensions = $derived(
    Object.entries(config.niveaux_tension).sort(([a], [b]) => Number(a) - Number(b)),
  );
</script>

<section>
  <h2>Légende</h2>
  <h3>Lignes</h3>
  <ul>
    {#each Object.entries(config.etats) as [cle, etat] (cle)}
      {@const style = styleEtat(config, cle, preferences.filtreDaltonisme)}
      <li title={etat.description}>
        <svg width="34" height="12" aria-hidden="true">
          <line x1="3" y1="6" x2="31" y2="6" stroke={lisere} stroke-width="6" />
          <line
            x1="3"
            y1="6"
            x2="31"
            y2="6"
            stroke={lisibleSurFond(style.couleur, sombre)}
            stroke-width="3"
            stroke-dasharray={style.pointilles ?? undefined}
            stroke-linecap="round"
          />
        </svg>
        {etat.libelle}
      </li>
    {/each}
    {#if tensions.length > 1}
      <li class="tensions">
        {#each tensions as [kv, niveau] (kv)}
          <span>
            <svg width="22" height="12" aria-hidden="true">
              <line
                x1="2"
                y1="6"
                x2="20"
                y2="6"
                stroke={encre}
                stroke-width={niveau.epaisseur}
                stroke-linecap="round"
              />
            </svg>
            {niveau.libelle}
          </span>
        {/each}
      </li>
    {/if}
  </ul>

  <h3>Postes</h3>
  <ul>
    {#each Object.entries(config.types_postes) as [cle, type] (cle)}
      <li>
        <svg width="20" height="20" aria-hidden="true">
          <path
            transform="translate(10 10)"
            d={cheminSymbole(type.symbole, type.est_source ? 6 : 5.5)}
            fill={fondSymbole}
            stroke={encre}
            stroke-width="1.8"
            stroke-linejoin="round"
          />
          {#if type.est_source}<circle cx="10" cy="10" r="1.8" fill={encre} />{/if}
        </svg>
        {type.libelle}
      </li>
    {/each}
  </ul>

  <h3>Alertes</h3>
  <ul>
    <li>
      <svg width="34" height="14" aria-hidden="true">
        <line
          x1="5"
          y1="7"
          x2="29"
          y2="7"
          stroke="#fbb315"
          stroke-opacity="0.5"
          stroke-width="12"
          stroke-linecap="round"
        />
        <line x1="5" y1="7" x2="29" y2="7" stroke={encre} stroke-width="3" />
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
  h3 {
    margin: 8px 0 4px;
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--encre-secondaire);
  }
  h3:first-of-type {
    margin-top: 0;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 3px;
    font-size: 12px;
  }
  li {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .tensions {
    gap: 14px;
    margin-top: 2px;
    color: var(--encre-secondaire);
  }
  .tensions span {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }
  .gravites {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    margin-top: 6px;
  }
  .gravites .pastille {
    font-size: 11px;
  }
  p {
    margin: 6px 0 0;
    font-size: 11px;
  }
</style>
