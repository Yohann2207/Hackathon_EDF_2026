<!--
  Mode simulation : instant simulé (la frise n'est affichée qu'en exploration), puis liste des
  actions du scénario (lignes coupées ou remises en service, postes et lignes ajoutés), chacune
  retirable. Les outils sont sur la carte (OutilsCarte). Contraintes et risques N-1 sont
  recalculés à chaque changement ; rien n'est enregistré.
-->
<script lang="ts">
  import {
    app,
    basculerLigneSimulee,
    reinitialiserSimulation,
    retirerCatastropheSimulee,
    modifierLigneSimulee,
    modifierPosteSimule,
    retirerPosteSimule,
    scenarioCourant,
  } from '../lib/etat.svelte';
  import { estVide } from '../lib/scenario';
  import ChoixInstant from './ChoixInstant.svelte';
  import EstimationCouts from './EstimationCouts.svelte';
  import PlanificationTravaux from './PlanificationTravaux.svelte';
  import SimulationsSauvegardees from './SimulationsSauvegardees.svelte';

  const scenario = $derived(scenarioCourant());
  /** Action du scénario affichée dans la liste (retirable, et modifiable pour un poste). */
  interface Action {
    id: string;
    texte: string;
    retirer: (id: string) => void;
    modifier?: (id: string) => void;
  }

  const actions = $derived<Action[]>([
    ...scenario.horsService.map((id) => ({ id, texte: 'coupée', retirer: basculerLigneSimulee })),
    ...scenario.enService.map((id) => ({
      id,
      texte: 'remise en service',
      retirer: basculerLigneSimulee,
    })),
    ...scenario.catastrophes.map((c) => ({
      id: c.id,
      texte: `${libelleCatastrophe(c.type)} (${c.rayon_km} km) : ${c.lignes.length} ligne(s) hors service${
        c.postes.length ? `, ${c.postes.length} poste(s) touché(s)` : ''
      }`,
      retirer: retirerCatastropheSimulee,
    })),
    ...scenario.postesAjoutes.map((p) => ({
      id: p.id,
      texte: `poste ajouté${p.consommation_mw != null ? ` · ${p.consommation_mw} MW` : ''}`,
      retirer: retirerPosteSimule,
      modifier: modifierPosteSimule,
    })),
    ...scenario.lignesAjoutees.map((l) => ({
      id: l.id,
      texte: `ligne ${(l.type_liaison && app.config?.liaisons.types[l.type_liaison]?.toLowerCase()) || 'ajoutée'}`,
      retirer: basculerLigneSimulee,
      modifier: modifierLigneSimulee,
    })),
  ]);

  function libelleCatastrophe(type: string): string {
    return app.config?.regles_simulation.catastrophes.find((c) => c.id === type)?.libelle ?? type;
  }

  function nom(id: string): string {
    const reseau = app.reseau;
    return (
      reseau?.lignes.find((l) => l.id === id)?.nom ??
      reseau?.postes.find((p) => p.id === id)?.nom ??
      id
    );
  }
</script>

<section>
  <h2>
    Simulation
    {#if !estVide(scenario)}<span class="compteur alerte">{actions.length}</span>{/if}
  </h2>
  <ChoixInstant libelle="Instant simulé" bind:valeur={app.instant} />
  {#if app.etat?.temporalite === null}
    <p class="discret">Choisissez une date couverte pour appliquer un scénario.</p>
  {:else}
    <p class="discret aide">
      Utilisez les outils sur la carte : ✂ couper une ligne, ⟋ tirer une ligne entre deux postes, ⊕
      créer un poste sur un emplacement, ↶ / ↷ annuler ou rétablir. Une action qui isolerait une
      source est refusée : créez d'abord un autre chemin. L'outil « catastrophe naturelle » simule
      une inondation, un feu de forêt, un mouvement de terrain ou un risque littoral. Rien n'est
      enregistré.
    </p>
  {/if}
  {#if estVide(scenario)}
    {#if app.etat?.temporalite}
      <p class="discret">Aucune action pour l'instant.</p>
    {/if}
  {:else}
    <ul>
      {#each actions as action (action.id)}
        <li>
          <span class="texte-action">
            {#if action.id.startsWith('CAT-')}
              <strong>{action.texte}</strong>
            {:else}
              <strong>{nom(action.id)}</strong> : {action.texte}
            {/if}
          </span>
          {#if action.modifier}
            {@const modifier = action.modifier}
            <button
              class="fantome icone"
              onclick={() => modifier(action.id)}
              aria-label="Modifier {nom(action.id)}"
              title="Modifier les informations du poste">✎</button
            >
          {/if}
          <button
            class="fantome icone"
            onclick={() => action.retirer(action.id)}
            aria-label="Retirer {nom(action.id)}"
            title="Retirer cette action">×</button
          >
        </li>
      {/each}
    </ul>
    <button class="danger" onclick={reinitialiserSimulation}>Tout réinitialiser</button>
  {/if}
</section>
<PlanificationTravaux />
<EstimationCouts
  estimations={app.etat?.estimations ?? []}
  nomLigne={nom}
  onmodifier={modifierLigneSimulee}
/>
<SimulationsSauvegardees />

<style>
  h2 {
    margin-top: 0;
  }
  .aide {
    margin: 0 0 10px;
    padding: 8px 10px;
    line-height: 1.45;
    background: color-mix(in srgb, var(--comparaison) 7%, var(--surface));
    border: 1px solid color-mix(in srgb, var(--comparaison) 22%, transparent);
    border-radius: var(--rayon-moyen);
  }
  section > button {
    margin-bottom: 12px;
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
    align-items: center;
    gap: 4px;
    padding: 5px 6px 5px 10px;
    font-size: 13px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-left: 3px solid var(--comparaison);
    border-radius: var(--rayon-moyen);
  }
  .texte-action {
    flex: 1;
    min-width: 0;
  }
  .icone {
    width: 28px;
    height: 28px;
    padding: 0;
    font-size: 16px;
  }
</style>
