<!--
  Planification assistée des travaux : les lignes coupées dans la simulation sont les travaux à
  placer ; on choisit une durée et une fenêtre de dates, et le serveur propose le créneau qui
  ajoute le moins de risques (postes hors tension, risques N-1, secours, lignes indisponibles).
  La frise colorée montre le surcoût de risque de chaque journée ; un clic y emmène la carte.
-->
<script lang="ts">
  import { api, messageErreur } from '../lib/api';
  import { app, scenarioCourant } from '../lib/etat.svelte';
  import type { CreneauTravaux, JourPlanification, PlanTravaux } from '../lib/types';

  const JOUR_MS = 86_400_000;
  /** Jours proposés par défaut dans la fenêtre de recherche. */
  const FENETRE_DEFAUT_JOURS = 30;
  const DUREE_DEFAUT_JOURS = 3;

  /** Décale une date AAAA-MM-JJ d'un nombre de jours (calcul en UTC : sans heure d'été). */
  function ajouterJours(jour: string, nombre: number): string {
    return new Date(Date.parse(`${jour}T00:00:00Z`) + nombre * JOUR_MS).toISOString().slice(0, 10);
  }

  const parametres = $derived(app.config?.planification);
  const lignes = $derived(scenarioCourant().horsService);
  const nom = (id: string) => app.reseau?.lignes.find((l) => l.id === id)?.nom ?? id;

  let duree = $state(DUREE_DEFAUT_JOURS);
  /** Fenêtre : par défaut le jour affiché sur la frise et les 30 suivants, modifiable. */
  let debutSaisi = $state<string | null>(null);
  let finSaisie = $state<string | null>(null);
  const debut = $derived(debutSaisi ?? app.instant.slice(0, 10));
  const fin = $derived(finSaisie ?? ajouterJours(debut, FENETRE_DEFAUT_JOURS - 1));
  let plan = $state<PlanTravaux | null>(null);
  let chargement = $state(false);
  let erreur = $state<string | null>(null);

  const meilleur = $derived(plan?.creneaux[0] ?? null);
  const jourSelectionne = $derived(app.instant.slice(0, 10));

  async function chercher() {
    if (!lignes.length) return;
    chargement = true;
    erreur = null;
    try {
      plan = await api.planification({
        lignes: $state.snapshot(lignes),
        duree_jours: duree,
        debut,
        fin,
      });
    } catch (e) {
      plan = null;
      erreur = messageErreur(e);
    } finally {
      chargement = false;
    }
  }

  /** Place la carte sur un jour du plan, à l'heure d'évaluation de la configuration. */
  function aller(jour: string) {
    const heure = parametres?.heure_echantillon.slice(0, 5) ?? '12:00';
    app.instant = `${jour}T${heure}`;
  }

  const formaterJour = (jour: string) =>
    new Date(`${jour}T00:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });

  /** Couleur d'une journée : du vert (aucun risque ajouté) au rouge (le pire de la fenêtre). */
  function couleur(j: JourPlanification, pire: number): string {
    if (!j.evaluable) return '#dfe5ec';
    if (j.interdit) return '#9aa5b1';
    const t = pire > 0 ? Math.min(1, j.surcout / pire) : 0;
    return t < 0.34 ? '#1f8a4c' : t < 0.67 ? '#d98a00' : '#b3261e';
  }

  function hauteur(j: JourPlanification, pire: number): number {
    if (!j.evaluable || j.interdit) return 100;
    return 12 + (pire > 0 ? Math.min(1, j.surcout / pire) : 0) * 88;
  }

  function titre(j: JourPlanification): string {
    if (!j.evaluable || j.interdit) return `${formaterJour(j.jour)} : ${j.motif}`;
    return `${formaterJour(j.jour)} : +${j.surcout} point(s) de risque, ${j.risques_n1} risque(s) N-1`;
  }

  const dansMeilleur = (j: JourPlanification, c: CreneauTravaux | null) =>
    c !== null && j.jour >= c.debut && j.jour <= c.fin;
</script>

<section>
  <h2>Planifier des travaux</h2>
  {#if !lignes.length}
    <p class="discret">
      Coupez une ou plusieurs lignes sur la carte (✂) : ce sont les travaux à placer. L'application
      cherchera la période où cette consignation crée le moins de risques.
    </p>
  {:else if parametres}
    <p class="discret">
      Travaux sur <strong>{lignes.map(nom).join(', ')}</strong>.
    </p>
    <div class="champs">
      <label>
        Durée (jours)
        <input type="number" min="1" max={parametres.duree_max_jours} bind:value={duree} />
      </label>
      <label>
        Du
        <input type="date" value={debut} oninput={(e) => (debutSaisi = e.currentTarget.value)} />
      </label>
      <label>
        Au
        <input type="date" value={fin} oninput={(e) => (finSaisie = e.currentTarget.value)} />
      </label>
    </div>
    <button class="chercher" onclick={chercher} disabled={chargement}>
      {chargement ? 'Calcul…' : 'Trouver le meilleur créneau'}
    </button>
  {/if}

  {#if erreur}
    <p class="erreur" role="alert">{erreur}</p>
  {/if}

  {#if plan}
    {#if meilleur}
      <p class="recommande">
        Meilleur créneau : <strong
          >{formaterJour(meilleur.debut)} → {formaterJour(meilleur.fin)}</strong
        >
        <small>
          {meilleur.surcout_total === 0
            ? 'aucun risque ajouté'
            : `+${meilleur.surcout_total} point(s) de risque`}
          · pire jour : {meilleur.score_pire_jour}/100
        </small>
      </p>
      <button onclick={() => aller(meilleur.debut)}>Voir ce créneau sur la carte</button>
    {:else}
      <p class="discret">
        Aucun créneau possible dans cette fenêtre : jours sans donnée, ou consignation refusée (une
        source serait isolée).
      </p>
    {/if}

    <div class="frise" role="group" aria-label="Risque ajouté par les travaux, jour par jour">
      {#each plan.jours as j (j.jour)}
        <button
          class="jour"
          class:choisi={dansMeilleur(j, meilleur)}
          class:courant={j.jour === jourSelectionne}
          style:height="{hauteur(j, plan.pire_surcout)}%"
          style:background={couleur(j, plan.pire_surcout)}
          title={titre(j)}
          aria-label={titre(j)}
          onclick={() => aller(j.jour)}
        ></button>
      {/each}
    </div>
    <div class="legende-frise">
      <span>{formaterJour(plan.debut)}</span>
      <span>
        <i style:background="#1f8a4c"></i> peu risqué <i style:background="#b3261e"></i> très risqué
      </span>
      <span>{formaterJour(plan.fin)}</span>
    </div>

    {#if plan.creneaux.length > 1}
      <h3>Autres créneaux</h3>
      <ul>
        {#each plan.creneaux.slice(1) as c (c.debut)}
          <li>
            <span>
              {formaterJour(c.debut)} → {formaterJour(c.fin)}
              <small>+{c.surcout_total} pt · pire jour {c.score_pire_jour}/100</small>
            </span>
            <button onclick={() => aller(c.debut)}>Voir</button>
          </li>
        {/each}
      </ul>
    {/if}
    <p class="discret note">
      Chaque journée est évaluée à {parametres?.heure_echantillon.slice(0, 5) ?? '12:00'}, avec les
      autres travaux déjà programmés.
    </p>
  {/if}
</section>

<style>
  h2 {
    margin-top: 0;
  }
  h3 {
    margin: 12px 0 4px;
    font-size: 13px;
  }
  .champs {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 8px;
  }
  label {
    display: grid;
    gap: 2px;
    font-size: 12px;
    font-weight: 600;
  }
  input[type='number'] {
    width: 72px;
  }
  .chercher {
    margin-bottom: 10px;
  }
  .erreur {
    color: #b3261e;
  }
  .recommande {
    display: grid;
    margin: 8px 0 4px;
  }
  .recommande small {
    color: var(--encre-secondaire);
  }
  .frise {
    display: flex;
    align-items: flex-end;
    gap: 1px;
    height: 56px;
    margin-top: 10px;
  }
  .jour {
    flex: 1 1 0;
    min-width: 2px;
    padding: 0;
    border: 0;
    border-radius: 2px 2px 0 0;
    cursor: pointer;
    opacity: 0.55;
  }
  .jour.choisi {
    opacity: 1;
    outline: 2px solid var(--accent-secondaire, #fe5716);
    outline-offset: 1px;
  }
  .jour.courant {
    box-shadow: 0 2px 0 0 #0b1f3a;
  }
  .legende-frise {
    display: flex;
    justify-content: space-between;
    margin-top: 4px;
    font-size: 11px;
    color: var(--encre-secondaire);
  }
  .legende-frise i {
    display: inline-block;
    width: 9px;
    height: 9px;
    margin: 0 3px 0 6px;
    border-radius: 2px;
  }
  ul {
    list-style: none;
    padding: 0;
    margin: 0;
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
  li small {
    display: block;
    color: var(--encre-secondaire);
  }
  .note {
    margin-top: 8px;
    font-size: 11px;
  }
</style>
