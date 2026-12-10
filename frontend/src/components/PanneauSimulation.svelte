<!--
  Mode simulation : un clic sur une ligne la met virtuellement hors service (ou remet en
  service une ligne consignée). Les contraintes et risques N-1 sont recalculés à chaque
  changement ; rien n'est enregistré.
-->
<script lang="ts">
  import { app, basculerLigneSimulee, reinitialiserSimulation } from '../lib/etat.svelte';

  const simulees = $derived([
    ...app.simulation.horsService.map((id) => ({ id, action: 'hors service' })),
    ...app.simulation.enService.map((id) => ({ id, action: 'remise en service' })),
  ]);

  function nomLigne(id: string): string {
    return app.reseau?.lignes.find((l) => l.id === id)?.nom ?? id;
  }
</script>

<section>
  <h2>Simulation</h2>
  {#if app.etat?.temporalite === null}
    <p class="discret">Choisissez une date couverte pour appliquer un scénario.</p>
  {:else}
    <p class="discret">
      Cliquez sur une ligne du schéma pour la mettre virtuellement hors service. Cliquez sur une
      deuxième ligne pour simuler la perte d'un second ouvrage. Rien n'est enregistré.
    </p>
  {/if}
  {#if simulees.length === 0}
    {#if app.etat?.temporalite}
      <p class="discret">Aucune ligne simulée.</p>
    {/if}
  {:else}
    <ul>
      {#each simulees as ligne (ligne.id)}
        <li>
          <span><strong>{nomLigne(ligne.id)}</strong> : {ligne.action}</span>
          <button onclick={() => basculerLigneSimulee(ligne.id)} aria-label="Retirer">×</button>
        </li>
      {/each}
    </ul>
    <button onclick={reinitialiserSimulation}>Tout réinitialiser</button>
  {/if}
</section>

<style>
  h2 {
    margin-top: 0;
  }
  ul {
    list-style: none;
    padding: 0;
    margin: 0 0 8px;
    display: grid;
    gap: 4px;
  }
  li {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    border: 1px solid var(--bordure);
    border-radius: 6px;
    padding: 4px 8px;
  }
</style>
