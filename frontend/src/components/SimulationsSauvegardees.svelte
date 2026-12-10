<!--
  Simulations sauvegardées (mode simulation) : enregistrer la simulation en cours sous un nom,
  puis la comparer côte à côte avec la situation réelle, ou la supprimer. Les sauvegardes sont
  en base (partagées par tous les utilisateurs) ; le serveur refuse une simulation invalide.
-->
<script lang="ts">
  import { messageErreur } from '../lib/api';
  import {
    app,
    comparerAvecScenario,
    sauvegarderSimulation,
    scenarioCourant,
    supprimerScenarioSauvegarde,
  } from '../lib/etat.svelte';
  import { estVide } from '../lib/scenario';
  import { formaterDateHeure } from '../lib/temps';
  import type { ScenarioSauvegarde } from '../lib/types';

  let nom = $state('');
  let enCours = $state(false);
  let message = $state<{ texte: string; erreur: boolean } | null>(null);

  const vide = $derived(estVide(scenarioCourant()));

  /** Nombre d'actions d'une sauvegarde, pour la liste. */
  function resume(s: ScenarioSauvegarde): string {
    const c = s.scenario;
    const morceaux = [
      [c.lignes_hors_service.length, 'coupure(s)'],
      [c.lignes_en_service.length, 'remise(s) en service'],
      [c.postes_ajoutes.length, 'poste(s) ajouté(s)'],
      [c.lignes_ajoutees.length, 'ligne(s) ajoutée(s)'],
    ] as const;
    return morceaux
      .filter(([n]) => n > 0)
      .map(([n, texte]) => `${n} ${texte}`)
      .join(', ');
  }

  async function sauvegarder(evenement: SubmitEvent) {
    evenement.preventDefault();
    if (!nom.trim() || vide) return;
    enCours = true;
    try {
      const scenario = await sauvegarderSimulation(nom.trim());
      message = { texte: `« ${scenario.nom} » sauvegardée.`, erreur: false };
      nom = '';
    } catch (erreur) {
      message = { texte: messageErreur(erreur), erreur: true };
    } finally {
      enCours = false;
    }
  }

  async function supprimer(s: ScenarioSauvegarde) {
    if (!confirm(`Supprimer la simulation « ${s.nom} » ?`)) return;
    try {
      await supprimerScenarioSauvegarde(s.id);
    } catch (erreur) {
      message = { texte: messageErreur(erreur), erreur: true };
    }
  }
</script>

<section>
  <h2>Sauvegarder</h2>
  <form onsubmit={sauvegarder}>
    <input
      type="text"
      bind:value={nom}
      maxlength="80"
      placeholder={vide ? "Faites d'abord une action" : 'Nom de la simulation'}
      aria-label="Nom de la simulation à sauvegarder"
      disabled={vide || enCours}
    />
    <button type="submit" disabled={vide || enCours || !nom.trim()}>💾 Sauvegarder</button>
  </form>
  {#if message}
    <p class:erreur={message.erreur} role={message.erreur ? 'alert' : 'status'}>{message.texte}</p>
  {/if}

  {#if app.scenarios.length}
    <h3>Simulations sauvegardées</h3>
    <ul>
      {#each app.scenarios as s (s.id)}
        <li>
          <div class="texte">
            <strong>{s.nom}</strong>
            <span class="discret">{formaterDateHeure(s.instant)} · {resume(s)}</span>
          </div>
          <button
            onclick={() => comparerAvecScenario(s.id)}
            title="Comparer avec la situation réelle">Comparer</button
          >
          <button onclick={() => supprimer(s)} aria-label="Supprimer {s.nom}">×</button>
        </li>
      {/each}
    </ul>
  {/if}
</section>

<style>
  form {
    display: flex;
    gap: 4px;
  }
  form input {
    flex: 1;
    min-width: 0;
  }
  h3 {
    margin: 12px 0 6px;
    font-size: 14px;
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
    align-items: center;
    gap: 6px;
    border: 1px solid var(--bordure);
    border-radius: 6px;
    padding: 4px 8px;
  }
  .texte {
    flex: 1;
    display: grid;
    min-width: 0;
  }
  .texte span {
    font-size: 12px;
  }
  p {
    margin: 6px 0 0;
    font-size: 13px;
  }
  .erreur {
    color: var(--encre);
    border-left: 3px solid #dc3c3d;
    padding-left: 6px;
  }
</style>
