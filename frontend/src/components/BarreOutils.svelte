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
  <summary>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4-4m4 4 4-4M5 19h14" /></svg>
    Exporter
  </summary>
  <section>
    <div class="boutons">
      <button disabled={!svg} onclick={() => svg && exporterSvg(svg, nomFichier('svg'))}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 17 9 9l5 5 6-8M4 20h16" />
        </svg>
        SVG
      </button>
      <button disabled={!svg} onclick={telechargerPng}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
          <path d="m4 17 5-5 4 4 3-3 4 4M15 9.5h.01" />
        </svg>
        PNG
      </button>
      <button
        class="primaire word"
        disabled={!app.instant || wordEnCours || accesLocal.horsConnexion}
        onclick={telechargerRapportWord}
      >
        {#if wordEnCours}
          <span class="rotation" aria-hidden="true"></span>
        {:else}
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M6 3h8l4 4v14H6z" />
            <path d="M14 3v4h4M9 12l1.2 5 1.8-4 1.8 4L15 12" />
          </svg>
        {/if}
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
  <summary>
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 7h16M4 12h10M4 17h7M17 14v7m-3-3 3 3 3-3" />
    </svg>
    Programme de travaux
  </summary>
  <section>
    <input
      type="file"
      accept=".csv"
      onchange={choisirFichier}
      aria-label="Fichier du programme"
      disabled={accesLocal.horsConnexion}
    />
    <button
      class="primaire"
      disabled={!fichier || envoiEnCours || accesLocal.horsConnexion}
      onclick={importer}
    >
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
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
    font-size: 13px;
    font-weight: 650;
    color: var(--titre-panneau);
    white-space: nowrap;
    list-style: none;
    user-select: none;
  }
  summary::-webkit-details-marker {
    display: none;
  }
  summary::after {
    content: '';
    width: 7px;
    height: 7px;
    margin-left: auto;
    border-right: 2px solid currentColor;
    border-bottom: 2px solid currentColor;
    transform: rotate(45deg) translate(-2px, -2px);
    transition: transform var(--transition);
    opacity: 0.55;
  }
  details[open] > summary::after {
    transform: rotate(-135deg) translate(-2px, -2px);
  }
  summary svg,
  .boutons svg {
    width: 17px;
    height: 17px;
    flex: 0 0 auto;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.9;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  summary svg {
    color: var(--edf-orange);
  }
  section {
    padding-top: 10px;
  }
  .boutons {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
  }
  .boutons button {
    min-height: 34px;
  }
  .word {
    grid-column: 1 / -1;
  }
  .word .rotation {
    width: 14px;
    height: 14px;
    border-color: rgb(255 255 255 / 0.35);
    border-top-color: #ffffff;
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
