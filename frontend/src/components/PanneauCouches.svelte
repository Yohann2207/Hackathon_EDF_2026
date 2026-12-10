<!-- Cases à cocher des couches du schéma (liste, libellés et visibilité initiale : couches.yaml). -->
<script lang="ts">
  import { app, planifierRafraichissement } from '../lib/etat.svelte';
</script>

{#if app.config}
  <section>
    <h2>Couches</h2>
    {#each app.config.couches as couche (couche.id)}
      <label title={couche.description}>
        <input
          type="checkbox"
          bind:checked={app.couches[couche.id]}
          onchange={() => couche.id === 'transits' && planifierRafraichissement()}
        />
        {couche.libelle}
      </label>
    {/each}
  </section>
{/if}

<style>
  section h2 {
    margin-top: 0;
  }
  label {
    display: flex;
    gap: 8px;
    align-items: center;
    padding: 3px 0;
    cursor: pointer;
  }
</style>
