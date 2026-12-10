<!--
  Exports (schéma affiché en SVG ou PNG, rapport Word de la journée produit par le serveur)
  et import d'un nouveau programme de travaux.
-->
<script lang="ts">
  import { accesLocal } from '../lib/accesLocal.svelte';
  import { api, ErreurApi, messageErreur } from '../lib/api';
  import { app, invaliderEvenements } from '../lib/etat.svelte';
  import { exporterPng, exporterSvg, telecharger } from '../lib/export';
  import type { RapportImport } from '../lib/types';

  let { svg }: { svg?: SVGSVGElement } = $props();

  let fichier = $state<File | null>(null);
  let rapport = $state<RapportImport | null>(null);
  let erreur = $state('');
  let details = $state<string[]>([]);
  let envoiEnCours = $state(false);
  let wordEnCours = $state(false);
  let erreurWord = $state('');

  const nomFichier = (extension: string) =>
    `reseau_${app.instant.replace(/[:T]/g, '-')}.${extension}`;

  async function telechargerPng() {
    if (!svg) return;
    try {
      await exporterPng(svg, nomFichier('png'));
    } catch (e) {
      erreur = messageErreur(e);
    }
  }

  async function telechargerRapportWord() {
    const jour = app.instant.slice(0, 10);
    const heure = app.instant.slice(11, 16);
    wordEnCours = true;
    erreurWord = '';
    try {
      const rapport = await api.rapportWord(jour, heure);
      telecharger(rapport, `rapport_reseau_${jour}.docx`);
    } catch (e) {
      erreurWord = messageErreur(e);
    } finally {
      wordEnCours = false;
    }
  }

  function choisirFichier(evenement: Event) {
    fichier = (evenement.currentTarget as HTMLInputElement).files?.[0] ?? null;
    rapport = null;
    erreur = '';
    details = [];
  }

  async function importer() {
    if (!fichier) return;
    envoiEnCours = true;
    try {
      rapport = await api.importer('travaux', fichier);
      erreur = '';
      details = [];
      invaliderEvenements();
    } catch (e) {
      erreur = messageErreur(e);
      details = e instanceof ErreurApi ? e.details : [];
    } finally {
      envoiEnCours = false;
    }
  }
</script>

<details class="panneau">
  <summary>Exporter</summary>
  <section>
    <div class="boutons">
      <button disabled={!svg} onclick={() => svg && exporterSvg(svg, nomFichier('svg'))}>SVG</button
      >
      <button disabled={!svg} onclick={telechargerPng}>PNG</button>
      <button
        disabled={!app.instant || wordEnCours || accesLocal.horsConnexion}
        onclick={telechargerRapportWord}
      >
        {wordEnCours ? 'Rapport en cours…' : 'Rapport Word'}
      </button>
    </div>
    <p class="discret">
      {accesLocal.horsConnexion
        ? 'Les exports SVG et PNG restent disponibles. Le rapport Word exige le serveur.'
        : 'SVG et PNG : schéma affiché. Word : journée complète, avec contraintes.'}
    </p>
    {#if erreurWord}
      <p class="echec" role="alert">{erreurWord}</p>
    {/if}
  </section>
</details>

<details class="panneau">
  <summary>Programme de travaux</summary>
  <section>
    <input
      type="file"
      accept=".csv"
      onchange={choisirFichier}
      aria-label="Fichier du programme"
      disabled={accesLocal.horsConnexion}
    />
    <button disabled={!fichier || envoiEnCours || accesLocal.horsConnexion} onclick={importer}>
      {envoiEnCours ? 'Import…' : 'Importer'}
    </button>
    {#if accesLocal.horsConnexion}<p class="discret">L’import exige le serveur.</p>{/if}
    {#if rapport}
      <p class="succes">
        {rapport.nb_enregistrements} travaux importés{rapport.remplacement
          ? ' (programme précédent remplacé)'
          : ''}.
      </p>
      {#each rapport.avertissements as avertissement (avertissement)}
        <p class="discret">⚠ {avertissement}</p>
      {/each}
    {/if}
    {#if erreur}
      <p class="echec" role="alert">{erreur}</p>
      {#if details.length}
        <ul class="discret">
          {#each details as detail (detail)}<li>{detail}</li>{/each}
        </ul>
      {/if}
    {/if}
  </section>
</details>

<style>
  details {
    min-width: 0;
  }
  summary {
    cursor: pointer;
    font-weight: 650;
    color: var(--titre-panneau);
  }
  section {
    padding-top: 8px;
  }
  .boutons {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }
  input[type='file'] {
    width: 100%;
    margin-bottom: 6px;
  }
  .succes {
    color: #006c10;
  }
  .echec {
    color: #b3261e;
  }
  ul {
    padding-left: 16px;
  }
</style>
