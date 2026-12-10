<!-- En-tête : nom de l'application et du réseau, choix du mode, indicateur de chargement. -->
<script lang="ts">
  import OptionsAccessibilite from './OptionsAccessibilite.svelte';
  import { preferences, enregistrerPreferences } from '../lib/accessibilite.svelte';
  import { app, changerMode, type Mode } from '../lib/etat.svelte';

  let { onDeconnexion }: { onDeconnexion: () => void } = $props();
  let menuOuvert = $state(false);
  let conteneurMenu: HTMLDivElement | undefined = $state();
  let dialogueAccessibilite: HTMLDialogElement | undefined = $state();

  const MODES: { id: Mode; libelle: string; aide: string }[] = [
    { id: 'exploration', libelle: 'Exploration', aide: 'Naviguer dans le temps' },
    { id: 'comparaison', libelle: 'Comparaison', aide: 'Comparer deux instants' },
    { id: 'simulation', libelle: 'Simulation', aide: 'Consigner des lignes virtuellement' },
    { id: 'visualisation', libelle: 'Visualisation', aide: 'Ouvrir le tableau de bord' },
  ];

  function basculerTheme(evenement: Event): void {
    preferences.theme = (evenement.currentTarget as HTMLInputElement).checked ? 'sombre' : 'clair';
    enregistrerPreferences();
  }

  function fermerMenuExterieur(evenement: MouseEvent): void {
    if (evenement.target instanceof Node && !conteneurMenu?.contains(evenement.target)) {
      menuOuvert = false;
    }
  }

  function fermerMenuEchap(evenement: KeyboardEvent): void {
    if (evenement.key === 'Escape') menuOuvert = false;
  }

  function ouvrirAccessibilite(): void {
    menuOuvert = false;
    dialogueAccessibilite?.showModal();
  }
</script>

<svelte:window onclick={fermerMenuExterieur} onkeydown={fermerMenuEchap} />

<header>
  <div class="menu-conteneur" bind:this={conteneurMenu}>
    <button
      class="burger"
      type="button"
      aria-label={menuOuvert ? 'Fermer le menu' : 'Ouvrir le menu'}
      aria-expanded={menuOuvert}
      aria-controls="menu-principal"
      onclick={() => (menuOuvert = !menuOuvert)}
    >
      <span aria-hidden="true">☰</span>
    </button>
    {#if menuOuvert}
      <div class="menu-deroulant" id="menu-principal">
        <label class="bascule-theme">
          <input
            type="checkbox"
            role="switch"
            aria-label="Mode sombre"
            checked={preferences.theme === 'sombre'}
            onchange={basculerTheme}
          />
          <span class="piste-bascule" aria-hidden="true"><span></span></span>
          <span>Mode sombre</span>
        </label>
        <button type="button" onclick={ouvrirAccessibilite}>Paramètres d’accessibilité</button>
      </div>
    {/if}
  </div>
  <img class="logo-edf" src="/edf-logo.svg" alt="EDF — Électricité de France" />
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
  <button onclick={onDeconnexion}>Déconnexion</button>
</header>
<dialog bind:this={dialogueAccessibilite} aria-labelledby="titre-dialogue-accessibilite">
  <div class="entete-dialogue">
    <h2 id="titre-dialogue-accessibilite">Paramètres d’accessibilité</h2>
    <button
      type="button"
      class="fermer-dialogue"
      aria-label="Fermer les paramètres d’accessibilité"
      onclick={() => dialogueAccessibilite?.close()}>×</button
    >
  </div>
  <OptionsAccessibilite />
</dialog>
{#if app.erreur && app.mode !== 'visualisation'}
  <div class="erreur" role="alert">{app.erreur}</div>
{/if}

<style>
  header {
    position: relative;
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 16px;
  }
  .menu-conteneur {
    position: relative;
    z-index: 20;
  }
  .burger {
    width: 38px;
    height: 38px;
    padding: 0;
    background: var(--accent-secondaire);
    border-color: var(--accent-secondaire);
    font-size: 22px;
    line-height: 1;
  }
  .burger:hover {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--accent-secondaire);
  }
  .menu-deroulant {
    position: absolute;
    top: calc(100% + 6px);
    left: 0;
    z-index: 20;
    display: grid;
    gap: 10px;
    width: max-content;
    min-width: 230px;
    padding: 12px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre);
  }
  .menu-deroulant > button {
    text-align: left;
  }
  .bascule-theme {
    display: flex;
    align-items: center;
    gap: 9px;
    cursor: pointer;
  }
  .bascule-theme input {
    position: absolute;
    width: 1px;
    height: 1px;
    opacity: 0;
  }
  .piste-bascule {
    display: inline-flex;
    width: 34px;
    height: 20px;
    align-items: center;
    padding: 2px;
    background: var(--bordure);
    border-radius: 999px;
    transition: background 120ms ease;
  }
  .piste-bascule span {
    width: 16px;
    height: 16px;
    background: var(--surface);
    border-radius: 50%;
    transition: transform 120ms ease;
  }
  .bascule-theme input:checked + .piste-bascule {
    background: var(--accent);
  }
  .bascule-theme input:checked + .piste-bascule span {
    transform: translateX(14px);
  }
  .bascule-theme input:focus-visible + .piste-bascule {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  dialog {
    width: min(460px, calc(100vw - 32px));
    max-height: min(90vh, 700px);
    margin: auto;
    padding: 18px;
    overflow-y: auto;
    color: var(--encre);
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre);
  }
  dialog::backdrop {
    background: rgb(15 23 42 / 45%);
  }
  .entete-dialogue {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 14px;
  }
  .entete-dialogue h2 {
    margin: 0;
  }
  .fermer-dialogue {
    width: 32px;
    height: 32px;
    padding: 0;
    font-size: 20px;
  }
  .titre {
    display: flex;
    flex-direction: column;
    flex: 1;
  }
  .logo-edf {
    display: block;
    width: 82px;
    height: 38px;
    padding: 5px;
    object-fit: contain;
    border-radius: 5px;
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
