<!-- Cases à cocher des couches du schéma (liste, libellés et visibilité initiale : couches.yaml). -->
<script lang="ts">
  import { app, planifierRafraichissement } from '../lib/etat.svelte';

  const lignesSansPosition = $derived(
    app.reseau?.lignes.filter((ligne) => ligne.trace.length === 0).length ?? 0,
  );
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
    {#if app.reseau?.fond_carte}
      <p class="discret">Les liaisons sont dessinées entre les postes d’après le classeur.</p>
      {#if lignesSansPosition === 1}
        <p class="discret">
          Une liaison est absente de la carte faute de coordonnées à une extrémité.
        </p>
      {:else if lignesSansPosition > 1}
        <p class="discret">
          {lignesSansPosition} liaisons sans coordonnées complètes sont absentes de la carte.
        </p>
      {/if}
    {/if}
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
