<!-- En-tête : nom de l'application et du réseau, choix du mode, indicateur de chargement. -->
<script lang="ts">
  import { app, changerMode, type Mode } from '../lib/etat.svelte';

  const MODES: { id: Mode; libelle: string; aide: string }[] = [
    { id: 'exploration', libelle: 'Exploration', aide: 'Naviguer dans le temps' },
    { id: 'comparaison', libelle: 'Comparaison', aide: 'Comparer deux instants' },
    { id: 'simulation', libelle: 'Simulation', aide: 'Consigner des lignes virtuellement' },
    { id: 'visualisation', libelle: 'Visualisation', aide: 'Ouvrir le tableau de bord' },
  ];
</script>

<header>
  <div class="titre">
    <h1>{app.config?.nom_application ?? 'Réseau HTB'}</h1>
    <span class="discret">{app.config?.nom_reseau ?? ''}</span>
  </div>
  <div class="modes" role="tablist" aria-label="Mode">
    {#each MODES as mode (mode.id)}
      <button
        role="tab"
        aria-selected={app.mode === mode.id}
        class:actif={app.mode === mode.id}
        title={mode.aide}
        onclick={() => changerMode(mode.id)}>{mode.libelle}</button
      >
    {/each}
  </div>
  <span class="chargement discret" aria-live="polite">{app.chargement ? 'Mise à jour…' : ''}</span>
</header>
{#if app.erreur && app.mode !== 'visualisation'}
  <div class="erreur" role="alert">{app.erreur}</div>
{/if}

<style>
  header {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 16px;
  }
  .titre {
    display: flex;
    flex-direction: column;
    flex: 1;
  }
  h1 {
    font-size: 18px;
    margin: 0;
  }
  .modes {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .chargement {
    min-width: 90px;
    text-align: right;
  }
  .erreur {
    background: #fdecea;
    color: #8a1c13;
    border: 1px solid #f5c2bc;
    border-radius: 6px;
    padding: 6px 10px;
  }
</style>
