<!--
  Mode comparaison : choix du second instant, vue superposée ou côte à côte,
  liste des lignes qui changent et des contraintes qui apparaissent ou disparaissent.
-->
<script lang="ts">
  import { api, messageErreur } from '../lib/api';
  import { app } from '../lib/etat.svelte';
  import { telecharger } from '../lib/export';
  import { decaler, formaterDateHeure } from '../lib/temps';
  import ListeContraintes from './ListeContraintes.svelte';

  const config = $derived(app.config);
  const diff = $derived(app.comparaison.diff);

  let wordEnCours = $state(false);
  let erreurWord = $state('');

  /** Télécharge le résumé Word de la comparaison affichée. */
  async function telechargerResume() {
    const { instant } = app;
    const { instant2 } = app.comparaison;
    wordEnCours = true;
    erreurWord = '';
    try {
      const document = await api.rapportComparaison(instant, instant2);
      const nom = `comparaison_${instant.replace(/[:T]/g, '-')}_${instant2.replace(/[:T]/g, '-')}.docx`;
      telecharger(document, nom);
    } catch (erreur) {
      erreurWord = messageErreur(erreur);
    } finally {
      wordEnCours = false;
    }
  }

  function libelleEtat(etat: string): string {
    return config?.etats[etat]?.libelle ?? etat;
  }
  function nomLigne(id: string): string {
    return app.reseau?.lignes.find((l) => l.id === id)?.nom ?? id;
  }
</script>

{#if config}
  <section>
    <h2>Comparer avec</h2>
    <input
      type="datetime-local"
      bind:value={app.comparaison.instant2}
      step="3600"
      aria-label="Second instant de la comparaison"
    />
    <div class="raccourcis">
      <button onclick={() => (app.comparaison.instant2 = decaler(app.instant, 1))}>+1 h</button>
      <button onclick={() => (app.comparaison.instant2 = decaler(app.instant, 24))}>+1 j</button>
      <button onclick={() => (app.comparaison.instant2 = decaler(app.instant, 24 * 7))}>+7 j</button
      >
      <button onclick={() => (app.comparaison.instant2 = decaler(app.instant, -24 * 7))}
        >−7 j</button
      >
    </div>
    <div class="raccourcis" role="group" aria-label="Présentation">
      <button
        class:actif={app.comparaison.vue === 'superposee'}
        onclick={() => (app.comparaison.vue = 'superposee')}>Un schéma, changements entourés</button
      >
      <button
        class:actif={app.comparaison.vue === 'cote-a-cote'}
        onclick={() => (app.comparaison.vue = 'cote-a-cote')}>Côte à côte</button
      >
    </div>
  </section>

  {#if diff?.donnees_disponibles === false}
    <p class="discret">La comparaison exige deux dates couvertes par le classeur.</p>
  {:else if diff}
    <section>
      <button class="word" disabled={wordEnCours} onclick={telechargerResume}>
        {wordEnCours ? 'Résumé en cours…' : 'Télécharger le résumé (Word)'}
      </button>
      {#if erreurWord}
        <p class="echec" role="alert">{erreurWord}</p>
      {/if}
    </section>
    <section>
      <h2>Lignes modifiées ({diff.changements.length})</h2>
      <p class="discret">
        Du {formaterDateHeure(diff.t1)} au {formaterDateHeure(diff.t2)}
      </p>
      {#if diff.changements.length === 0}
        <p class="discret">Aucune ligne ne change d'état.</p>
      {:else}
        <ul>
          {#each diff.changements as changement (changement.ligne_id)}
            <li>
              <strong>{nomLigne(changement.ligne_id)}</strong> :
              {libelleEtat(changement.avant.etat)} → {libelleEtat(changement.apres.etat)}
              {#if changement.annotation_modifiee && changement.apres.annotation}
                <div class="discret">{changement.apres.annotation}</div>
              {/if}
            </li>
          {/each}
        </ul>
      {/if}
    </section>
    <section>
      <h2>Contraintes apparues ({diff.contraintes_apparues.length})</h2>
      <ListeContraintes
        contraintes={diff.contraintes_apparues}
        {config}
        marque="+ "
        vide="Aucune."
      />
      <h2>Contraintes disparues ({diff.contraintes_disparues.length})</h2>
      <ListeContraintes
        contraintes={diff.contraintes_disparues}
        {config}
        marque="− "
        vide="Aucune."
      />
      <p class="discret">
        {diff.nb_contraintes_maintenues} contrainte(s) présente(s) aux deux instants.
      </p>
    </section>
  {/if}
{/if}

<style>
  section:first-child h2 {
    margin-top: 0;
  }
  .raccourcis {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    margin-top: 6px;
  }
  .word {
    width: 100%;
    margin-top: 14px;
  }
  .echec {
    color: #b3261e;
    font-weight: 600;
  }
  ul {
    margin: 0;
    padding-left: 18px;
    display: grid;
    gap: 4px;
  }
</style>
