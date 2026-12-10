<!--
  En-tête : menu (thème, accessibilité, hors connexion), logo et nom de l'application,
  choix du mode (contrôle segmenté avec icônes), déconnexion. Une fine barre orange
  animée court sous l'en-tête pendant qu'une situation se calcule.
-->
<script lang="ts">
  import OptionsAccessibilite from './OptionsAccessibilite.svelte';
  import CopieLocale from './CopieLocale.svelte';
  import { accesLocal } from '../lib/accesLocal.svelte';
  import { preferences, enregistrerPreferences } from '../lib/accessibilite.svelte';
  import { app, changerMode, type Mode } from '../lib/etat.svelte';

  let { onDeconnexion }: { onDeconnexion: () => void } = $props();
  let menuOuvert = $state(false);
  let conteneurMenu: HTMLDivElement | undefined = $state();
  let dialogueAccessibilite: HTMLDialogElement | undefined = $state();
  let dialogueCopie: HTMLDialogElement | undefined = $state();
  let dialogueRaccourcis: HTMLDialogElement | undefined = $state();

  /** Raccourcis présentés dans l'aide (touche « ? » ou menu). */
  const RACCOURCIS: { touches: string[]; action: string }[] = [
    { touches: ['←', '→'], action: 'Exploration : reculer ou avancer d’une heure' },
    { touches: ['Maj', '←', '→'], action: 'Exploration : reculer ou avancer d’un jour' },
    { touches: ['Espace'], action: 'Exploration : lancer ou mettre en pause la lecture du temps' },
    { touches: ['Molette'], action: 'Zoomer sur la carte ou sur la frise' },
    { touches: ['Glisser'], action: 'Déplacer la carte' },
    { touches: ['Échap'], action: 'Fermer la fenêtre de détail ou le tracé en cours' },
    { touches: ['Ctrl', 'Z'], action: 'Simulation : annuler la dernière action' },
    { touches: ['Ctrl', 'Y'], action: 'Simulation : rétablir l’action annulée' },
    { touches: ['?'], action: 'Afficher cette aide' },
  ];

  /** Modes de l'application ; `icone` : tracé SVG (24 × 24, trait). */
  const MODES: { id: Mode; libelle: string; aide: string; icone: string }[] = [
    {
      id: 'exploration',
      libelle: 'Exploration',
      aide: 'Naviguer dans le temps',
      icone: 'M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Zm0 0v14m6-12v14',
    },
    {
      id: 'comparaison',
      libelle: 'Comparaison',
      aide: 'Comparer deux instants',
      icone: 'M12 3v18M4 6h5v12H4zM15 6h5v12h-5z',
    },
    {
      id: 'simulation',
      libelle: 'Simulation',
      aide: 'Consigner des lignes virtuellement',
      icone: 'M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3M7.5 14h9',
    },
    {
      id: 'visualisation',
      libelle: 'Visualisation',
      aide: 'Ouvrir le tableau de bord',
      icone: 'M4 20V10m5.3 10V4m5.4 16v-7M20 20V8M3 20h18',
    },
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

  function surTouche(evenement: KeyboardEvent): void {
    if (evenement.key === 'Escape') menuOuvert = false;
    // « ? » ouvre l'aide, sauf pendant une saisie ou si une fenêtre est déjà ouverte.
    const cible = evenement.target;
    const saisie =
      cible instanceof Element && cible.closest('input, select, textarea, [contenteditable]');
    if (evenement.key === '?' && !saisie && !document.querySelector('dialog[open]')) {
      evenement.preventDefault();
      ouvrirRaccourcis();
    }
  }

  function ouvrirRaccourcis(): void {
    menuOuvert = false;
    dialogueRaccourcis?.showModal();
  }

  function ouvrirAccessibilite(): void {
    menuOuvert = false;
    dialogueAccessibilite?.showModal();
  }

  function ouvrirPreparation(): void {
    menuOuvert = false;
    dialogueCopie?.showModal();
  }
</script>

<svelte:window onclick={fermerMenuExterieur} onkeydown={surTouche} />

<header>
  <div class="menu-conteneur" bind:this={conteneurMenu}>
    <button
      class="burger fantome"
      type="button"
      aria-label={menuOuvert ? 'Fermer le menu' : 'Ouvrir le menu'}
      aria-expanded={menuOuvert}
      aria-controls="menu-principal"
      onclick={() => (menuOuvert = !menuOuvert)}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d={menuOuvert ? 'M6 6l12 12M18 6 6 18' : 'M4 7h16M4 12h16M4 17h16'} />
      </svg>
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
        <button type="button" class="fantome element-menu" onclick={ouvrirAccessibilite}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="4.5" r="1.8" />
            <path d="M5 8.5l7 1.5 7-1.5M12 10v4.5m0 0-3 6m3-6 3 6" />
          </svg>
          Paramètres d’accessibilité
        </button>
        <button type="button" class="fantome element-menu" onclick={ouvrirRaccourcis}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="2.5" y="6" width="19" height="12" rx="2.5" />
            <path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M8 14h8" />
          </svg>
          Raccourcis clavier
          <kbd class="indice">?</kbd>
        </button>
        {#if !accesLocal.horsConnexion}
          <button type="button" class="fantome element-menu" onclick={ouvrirPreparation}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 4v11m0 0-4-4m4 4 4-4M5 19h14" />
            </svg>
            Préparer hors connexion
          </button>
        {/if}
      </div>
    {/if}
  </div>
  <img class="logo-edf" src="/edf-logo.svg" alt="EDF — Électricité de France" />
  <span class="filet" aria-hidden="true"></span>
  <div class="titre">
    <h1>{app.config?.nom_application ?? 'Réseau HTB'}</h1>
    <span class="sous-titre">{app.config?.nom_reseau ?? ''}</span>
  </div>
  <div class="modes" role="tablist" aria-label="Mode">
    {#each MODES as mode (mode.id)}
      <button
        role="tab"
        aria-selected={app.mode === mode.id}
        class:choisi={app.mode === mode.id}
        disabled={mode.id === 'simulation' && accesLocal.horsConnexion}
        title={mode.id === 'simulation' && accesLocal.horsConnexion
          ? 'Le calcul de simulation exige le serveur.'
          : mode.aide}
        onclick={() => changerMode(mode.id)}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mode.icone} /></svg>
        <span>{mode.libelle}</span>
      </button>
    {/each}
  </div>
  <div class="droite">
    <span class="chargement" aria-live="polite">
      {#if app.chargement}
        <span class="rotation" aria-hidden="true"></span>
        <span class="texte-chargement">Mise à jour…</span>
      {/if}
    </span>
    <button class="deconnexion fantome" onclick={onDeconnexion} title="Se déconnecter">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4M10 16l-4-4 4-4M6 12h10" />
      </svg>
      <span>{accesLocal.horsConnexion ? 'Fermer la copie' : 'Déconnexion'}</span>
    </button>
  </div>
  {#if app.chargement}
    <span class="progression" aria-hidden="true"></span>
  {/if}
</header>
<dialog bind:this={dialogueAccessibilite} aria-labelledby="titre-dialogue-accessibilite">
  <div class="entete-dialogue">
    <h2 id="titre-dialogue-accessibilite">Paramètres d’accessibilité</h2>
    <button
      type="button"
      class="fermer-dialogue fantome"
      aria-label="Fermer les paramètres d’accessibilité"
      onclick={() => dialogueAccessibilite?.close()}>×</button
    >
  </div>
  <OptionsAccessibilite />
</dialog>
<dialog bind:this={dialogueRaccourcis} aria-labelledby="titre-dialogue-raccourcis">
  <div class="entete-dialogue">
    <h2 id="titre-dialogue-raccourcis">Raccourcis clavier</h2>
    <button
      type="button"
      class="fermer-dialogue fantome"
      aria-label="Fermer l’aide des raccourcis"
      onclick={() => dialogueRaccourcis?.close()}>×</button
    >
  </div>
  <dl class="raccourcis">
    {#each RACCOURCIS as raccourci (raccourci.action)}
      <div>
        <dt>
          {#each raccourci.touches as touche, i (i)}<kbd>{touche}</kbd>{/each}
        </dt>
        <dd>{raccourci.action}</dd>
      </div>
    {/each}
  </dl>
</dialog>
<dialog bind:this={dialogueCopie} aria-labelledby="titre-dialogue-copie">
  <div class="entete-dialogue">
    <h2 id="titre-dialogue-copie">Préparer hors connexion</h2>
    <button
      type="button"
      class="fermer-dialogue fantome"
      aria-label="Fermer la préparation hors connexion"
      onclick={() => dialogueCopie?.close()}>×</button
    >
  </div>
  <CopieLocale mode="preparer" />
</dialog>
{#if app.erreur && app.mode !== 'visualisation'}
  <div class="erreur" role="alert">
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 3 2 20h20L12 3Zm0 6v5m0 3v.5" />
    </svg>
    {app.erreur}
  </div>
{/if}

<style>
  header {
    position: relative;
    display: flex;
    align-items: center;
    gap: 14px;
    min-height: 52px;
    padding: 5px 16px;
    background: var(--surface);
    border-bottom: 1px solid var(--bordure);
    box-shadow: 0 1px 0 rgb(0 26 112 / 0.03);
  }
  /* Liseré orange EDF tout en haut de l'application. */
  header::before {
    content: '';
    position: absolute;
    inset: 0 0 auto;
    height: 3px;
    background: linear-gradient(90deg, var(--edf-orange), #ff9a3d 45%, var(--edf-bleu-vif));
  }
  svg {
    width: 18px;
    height: 18px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.9;
    stroke-linecap: round;
    stroke-linejoin: round;
    flex: 0 0 auto;
  }
  .menu-conteneur {
    position: relative;
    z-index: 40;
  }
  .burger {
    width: 38px;
    height: 38px;
    padding: 0;
  }
  .burger svg {
    width: 22px;
    height: 22px;
  }
  .menu-deroulant {
    position: absolute;
    top: calc(100% + 8px);
    left: 0;
    display: grid;
    gap: 4px;
    width: max-content;
    min-width: 250px;
    padding: 8px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre);
    animation: apparition 140ms ease-out;
  }
  .element-menu {
    justify-content: flex-start;
    gap: 10px;
    padding: 8px 10px;
    color: var(--encre);
    font-weight: 500;
  }
  .bascule-theme {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    border-radius: var(--rayon-moyen);
    cursor: pointer;
  }
  .bascule-theme:hover {
    background: var(--accent-clair);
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
    background: var(--bordure-forte);
    border-radius: 999px;
    transition: background var(--transition);
  }
  .piste-bascule span {
    width: 16px;
    height: 16px;
    background: #ffffff;
    border-radius: 50%;
    box-shadow: 0 1px 3px rgb(0 0 0 / 0.25);
    transition: transform var(--transition);
  }
  .bascule-theme input:checked + .piste-bascule {
    background: var(--accent);
  }
  .bascule-theme input:checked + .piste-bascule span {
    transform: translateX(14px);
  }
  .bascule-theme input:focus-visible + .piste-bascule {
    outline: 2px solid var(--accent-hover);
    outline-offset: 2px;
  }
  .logo-edf {
    display: block;
    width: 66px;
    height: 28px;
    object-fit: contain;
  }
  /* Sur fond sombre, le logo garde ses couleurs sur une pastille blanche. */
  :global(:root[data-theme='sombre']) .logo-edf {
    padding: 4px 8px;
    background: #ffffff;
    border-radius: 8px;
  }
  .filet {
    width: 1px;
    height: 30px;
    background: var(--bordure);
  }
  .titre {
    display: flex;
    flex: 0 1 auto;
    flex-direction: column;
    min-width: 0;
    margin-right: auto;
  }
  h1 {
    margin: 0;
    overflow: hidden;
    font-size: 17px;
    line-height: 1.2;
    color: var(--titre-panneau);
    letter-spacing: -0.01em;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  .sous-titre {
    color: var(--encre-secondaire);
    font-size: 12px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  /* Contrôle segmenté des modes. */
  .modes {
    display: flex;
    gap: 2px;
    padding: 3px;
    background: var(--plan);
    border: 1px solid var(--bordure);
    border-radius: 11px;
  }
  .modes button {
    gap: 7px;
    padding: 5px 13px;
    border-radius: 8px;
    background: transparent;
    color: var(--encre-secondaire);
    font-weight: 600;
  }
  .modes button:hover:not(:disabled) {
    background: var(--surface);
    color: var(--accent-texte);
  }
  .modes button.choisi {
    background: var(--surface);
    color: var(--accent-texte);
    box-shadow:
      0 1px 2px rgb(0 26 112 / 0.12),
      0 2px 6px -2px rgb(0 26 112 / 0.16);
  }
  .modes button.choisi svg {
    color: var(--edf-orange);
  }
  .droite {
    display: flex;
    align-items: center;
    gap: 6px;
    margin-left: auto;
  }
  .chargement {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    min-width: 112px;
    justify-content: flex-end;
    color: var(--encre-secondaire);
    font-size: 12px;
  }
  .deconnexion {
    gap: 7px;
  }
  .deconnexion:hover {
    color: var(--danger);
    background: color-mix(in srgb, var(--danger) 9%, transparent);
  }
  /* Barre de progression indéterminée (orange EDF) sous l'en-tête. */
  .progression {
    position: absolute;
    left: 0;
    right: 0;
    bottom: -1px;
    height: 2px;
    overflow: hidden;
  }
  .progression::after {
    content: '';
    position: absolute;
    inset: 0 auto 0 0;
    width: 35%;
    background: linear-gradient(90deg, transparent, var(--edf-orange), transparent);
    animation: glissement 1s ease-in-out infinite;
  }
  @keyframes glissement {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(300%);
    }
  }
  dialog {
    width: min(460px, calc(100vw - 32px));
    max-height: min(90vh, 700px);
    margin: auto;
    padding: 20px;
    overflow-y: auto;
    color: var(--encre);
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre);
  }
  dialog[open] {
    animation: apparition 160ms ease-out;
  }
  dialog::backdrop {
    background: rgb(0 15 60 / 0.45);
    backdrop-filter: blur(2px);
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
    font-size: 22px;
  }
  kbd {
    display: inline-grid;
    place-items: center;
    min-width: 24px;
    height: 24px;
    padding: 0 6px;
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    line-height: 1;
    color: var(--titre-panneau);
    background: var(--surface-2);
    border: 1px solid var(--bordure-forte);
    border-bottom-width: 2px;
    border-radius: 6px;
  }
  .indice {
    margin-left: auto;
    min-width: 20px;
    height: 20px;
    font-size: 11px;
  }
  .raccourcis {
    display: grid;
    gap: 2px;
    margin: 0;
  }
  .raccourcis div {
    display: grid;
    grid-template-columns: 120px 1fr;
    align-items: center;
    gap: 12px;
    padding: 7px 4px;
    border-bottom: 1px solid var(--bordure);
  }
  .raccourcis div:last-child {
    border-bottom: 0;
  }
  .raccourcis dt {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .raccourcis dd {
    margin: 0;
    font-size: 13px;
  }
  .erreur {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 8px 16px 0;
    padding: 8px 12px;
    color: #8a1c13;
    background: #fff1f0;
    border: 1px solid #f5c2bc;
    border-left: 4px solid var(--danger);
    border-radius: var(--rayon-moyen);
  }
  :global(:root[data-theme='sombre']) .erreur {
    color: #ffd2cd;
    background: #3a1717;
    border-color: #6b2a2a;
  }
  @media (max-width: 1280px) {
    .texte-chargement {
      display: none;
    }
    .chargement {
      min-width: 22px;
    }
  }
  @media (max-width: 1120px) {
    .deconnexion span {
      display: none;
    }
    .modes button {
      padding: 7px 10px;
    }
  }
  @media (max-width: 960px) {
    header {
      flex-wrap: wrap;
      gap: 8px 10px;
      padding: 8px 12px;
    }
    .modes {
      order: 10;
      flex: 1 1 100%;
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
    .modes button {
      padding: 7px 4px;
      min-height: 38px;
    }
    .droite {
      margin-left: auto;
    }
    .filet {
      display: none;
    }
  }
  @media (max-width: 560px) {
    header {
      gap: 8px;
    }
    .modes button span {
      font-size: 12px;
    }
    .modes button svg {
      display: none;
    }
    .logo-edf {
      width: 56px;
    }
    h1 {
      font-size: 15px;
    }
  }
  @media (max-width: 480px) {
    .modes {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .filet,
    .sous-titre {
      display: none;
    }
  }
</style>
