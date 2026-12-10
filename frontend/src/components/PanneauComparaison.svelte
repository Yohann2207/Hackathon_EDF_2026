<!--
  Mode comparaison : choix des deux instants (la frise n'est affichée qu'en exploration) ou
  d'une simulation sauvegardée, vue superposée ou côte à côte, liste des lignes qui changent et
  des contraintes qui apparaissent ou disparaissent.
-->
<script lang="ts">
  import { api, messageErreur } from '../lib/api';
  import { telecharger } from '../lib/export';
  import { app, comparerAvecInstant, comparerAvecScenario } from '../lib/etat.svelte';
  import { formaterDateHeure } from '../lib/temps';
  import ChoixInstant from './ChoixInstant.svelte';
  import EstimationCouts from './EstimationCouts.svelte';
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

  function couleurEtat(etat: string): string {
    return config?.etats[etat]?.style.couleur ?? '#9aa1ab';
  }
  const scenario = $derived(app.comparaison.scenario);
  /** Noms des ouvrages, y compris ceux ajoutés par la simulation comparée. */
  function nomLigne(id: string): string {
    const ajoutee = scenario?.scenario.lignes_ajoutees.find((l) => l.id === id);
    if (ajoutee) return `${nomPoste(ajoutee.poste_a)} - ${nomPoste(ajoutee.poste_b)}`;
    return app.reseau?.lignes.find((l) => l.id === id)?.nom ?? id;
  }
  function nomPoste(id: string): string {
    const ajoute = scenario?.scenario.postes_ajoutes.find((p) => p.id === id);
    if (ajoute) {
      return app.reseau?.emplacements.find((e) => e.id === ajoute.emplacement_id)?.nom ?? id;
    }
    return app.reseau?.postes.find((p) => p.id === id)?.nom ?? id;
  }

  function choisirSource(evenement: Event) {
    const valeur = (evenement.currentTarget as HTMLSelectElement).value;
    if (valeur === 'instant') comparerAvecInstant();
    else comparerAvecScenario(Number(valeur));
  }
</script>

{#if config}
  <section>
    <h2>Comparer</h2>
    <ChoixInstant libelle="Situation réelle" repere="A" bind:valeur={app.instant} />
    <label class="source">
      <span>Comparer avec</span>
      <select
        value={app.comparaison.scenarioId === null ? 'instant' : String(app.comparaison.scenarioId)}
        onchange={choisirSource}
      >
        <option value="instant">Un autre instant</option>
        {#if app.scenarios.length}
          <optgroup label="Simulations sauvegardées">
            {#each app.scenarios as s (s.id)}
              <option value={String(s.id)}>{s.nom}</option>
            {/each}
          </optgroup>
        {/if}
      </select>
    </label>
    {#if scenario}
      <p class="discret">
        Situation réelle à l'instant A ↔ simulation « {scenario.nom} » (calculée au
        {formaterDateHeure(scenario.instant)}), côte à côte.
      </p>
    {:else}
      <ChoixInstant
        libelle="Second instant"
        repere="B"
        bind:valeur={app.comparaison.instant2}
        reference={app.instant}
        pas={[1, 24, 24 * 7, -24 * 7]}
      />
      <div class="segments" role="group" aria-label="Présentation">
        <button
          class:choisi={app.comparaison.vue === 'superposee'}
          aria-pressed={app.comparaison.vue === 'superposee'}
          onclick={() => (app.comparaison.vue = 'superposee')}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="4" y="4" width="16" height="16" rx="3" />
            <path d="M8 15l3-4 2 2 3-4" />
          </svg>
          Superposée
        </button>
        <button
          class:choisi={app.comparaison.vue === 'cote-a-cote'}
          aria-pressed={app.comparaison.vue === 'cote-a-cote'}
          onclick={() => (app.comparaison.vue = 'cote-a-cote')}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="3" y="5" width="8" height="14" rx="2" />
            <rect x="13" y="5" width="8" height="14" rx="2" />
          </svg>
          Côte à côte
        </button>
      </div>
    {/if}
  </section>

  {#if diff?.donnees_disponibles === false}
    <p class="discret">La comparaison exige deux dates couvertes par le classeur.</p>
  {:else if diff}
    {#if scenario && app.comparaison.etat2?.estimations.length}
      <EstimationCouts estimations={app.comparaison.etat2.estimations} {nomLigne} />
    {/if}
    {#if diff.lignes_ajoutees.length}
      <section>
        <h2>Lignes ajoutées ({diff.lignes_ajoutees.length})</h2>
        <ul>
          {#each diff.lignes_ajoutees as id (id)}
            <li><strong>{nomLigne(id)}</strong></li>
          {/each}
        </ul>
      </section>
    {/if}
    <section>
      <button class="word primaire" disabled={wordEnCours} onclick={telechargerResume}>
        {#if wordEnCours}
          <span class="rotation" aria-hidden="true"></span>
        {:else}
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M6 3h8l4 4v14H6z" />
            <path d="M14 3v4h4M9 12l1.2 5 1.8-4 1.8 4L15 12" />
          </svg>
        {/if}
        {wordEnCours ? 'Résumé en cours…' : 'Télécharger le résumé (Word)'}
      </button>
      {#if erreurWord}
        <p class="echec" role="alert">{erreurWord}</p>
      {/if}
    </section>
    <section>
      <h2>
        Lignes modifiées
        <span class="compteur" class:alerte={diff.changements.length > 0}
          >{diff.changements.length}</span
        >
      </h2>
      <p class="discret">
        {#if scenario}
          Situation réelle du {formaterDateHeure(diff.t1)} → simulation « {scenario.nom} »
        {:else}
          Du {formaterDateHeure(diff.t1)} au {formaterDateHeure(diff.t2)}
        {/if}
      </p>
      {#if diff.changements.length === 0}
        <p class="discret">Aucune ligne ne change d'état.</p>
      {:else}
        <ul class="changements">
          {#each diff.changements as changement (changement.ligne_id)}
            <li>
              <strong>{nomLigne(changement.ligne_id)}</strong>
              <span class="transition-etat">
                <span class="etat">
                  <span class="puce" style:background={couleurEtat(changement.avant.etat)}></span>
                  {libelleEtat(changement.avant.etat)}
                </span>
                <span aria-hidden="true">→</span>
                <span class="etat">
                  <span class="puce" style:background={couleurEtat(changement.apres.etat)}></span>
                  {libelleEtat(changement.apres.etat)}
                </span>
              </span>
              {#if changement.annotation_modifiee && changement.apres.annotation}
                <span class="discret">{changement.apres.annotation}</span>
              {/if}
            </li>
          {/each}
        </ul>
      {/if}
    </section>
    <section>
      <h2>
        Contraintes apparues
        <span class="compteur" class:alerte={diff.contraintes_apparues.length > 0}
          >{diff.contraintes_apparues.length}</span
        >
      </h2>
      <ListeContraintes
        contraintes={diff.contraintes_apparues}
        {config}
        marque="+ "
        vide="Aucune."
      />
      <h2>
        Contraintes disparues <span class="compteur">{diff.contraintes_disparues.length}</span>
      </h2>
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
  .source {
    display: grid;
    gap: 5px;
    margin-bottom: 10px;
    font-size: 12px;
    font-weight: 650;
    color: var(--texte-libelle);
  }
  select {
    width: 100%;
    min-height: 34px;
    font-weight: 500;
  }
  /* Contrôle segmenté : vue superposée ou côte à côte. */
  .segments {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 2px;
    margin-top: 2px;
    padding: 3px;
    background: var(--plan);
    border: 1px solid var(--bordure);
    border-radius: 10px;
  }
  .segments button {
    gap: 6px;
    padding: 6px 8px;
    border-radius: 8px;
    background: transparent;
    color: var(--encre-secondaire);
  }
  .segments button:hover {
    background: var(--surface);
    color: var(--accent-texte);
  }
  .segments button.choisi {
    background: var(--surface);
    color: var(--accent-texte);
    box-shadow:
      0 1px 2px rgb(0 26 112 / 0.12),
      0 2px 6px -2px rgb(0 26 112 / 0.16);
  }
  svg {
    width: 16px;
    height: 16px;
    flex: 0 0 auto;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.9;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .word {
    width: 100%;
    min-height: 38px;
    margin-top: 14px;
  }
  .word .rotation {
    width: 14px;
    height: 14px;
    border-color: rgb(255 255 255 / 0.35);
    border-top-color: #ffffff;
  }
  .echec {
    color: var(--danger);
    font-weight: 600;
  }
  ul {
    margin: 0;
    padding-left: 18px;
    display: grid;
    gap: 4px;
  }
  .changements {
    padding: 0;
    list-style: none;
    gap: 6px;
  }
  .changements li {
    display: grid;
    gap: 4px;
    padding: 8px 10px;
    font-size: 13px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-left: 3px solid var(--comparaison);
    border-radius: var(--rayon-moyen);
  }
  .changements strong {
    color: var(--titre-panneau);
  }
  .transition-etat {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    color: var(--encre-secondaire);
  }
  .etat {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 1px 8px;
    border-radius: 999px;
    background: var(--surface-2);
    border: 1px solid var(--bordure);
    color: var(--encre);
    font-size: 12px;
    font-weight: 600;
  }
  .puce {
    width: 8px;
    height: 8px;
    border-radius: 50%;
  }
</style>
