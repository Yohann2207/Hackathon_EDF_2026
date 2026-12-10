<!--
  Barre d'outils posée sur la carte en mode simulation : sélection, couper, mettre un
  poste hors tension, ajouter une ligne, ajouter un poste, puis annuler / rétablir (Ctrl+Z, Ctrl+Y ou Ctrl+Maj+Z).
  Échap abandonne la ligne en cours de tracé. Avec l'outil « ajouter un poste », une barre
  de recherche filtre les communes affichées et propose les meilleures correspondances
  (Entrée = la première). Le nom de chaque outil s'affiche au survol ; un refus (règle
  d'exploitation) s'affiche sous la barre.
-->
<script lang="ts">
  import {
    ajouterPosteSurEmplacement,
    annulerSimulation,
    app,
    choisirOutil,
    choisirTypeCatastrophe,
    effacerMessageSimulation,
    typeCatastropheChoisi,
    retablirSimulation,
  } from '../lib/etat.svelte';
  import { peutAnnuler, peutRetablir } from '../lib/historique';
  import { emplacementsLibres, rechercherEmplacements, type OutilCarte } from '../lib/scenario';

  /** Nombre de communes proposées sous la barre de recherche. */
  const MAX_SUGGESTIONS = 8;
  /** Durée d'affichage d'un message de refus. */
  const DUREE_MESSAGE_MS = 6000;

  const outils: { id: OutilCarte; icone?: string; libelle: string }[] = [
    { id: 'selection', icone: '➤', libelle: 'Sélectionner (détails)' },
    { id: 'couper', icone: '✂', libelle: 'Couper / rétablir une ligne' },
    { id: 'hors_tension', icone: '⏻', libelle: 'Mettre un poste hors tension / le remettre' },
    { id: 'catastrophe', libelle: 'Simuler une catastrophe naturelle' },
    { id: 'ligne', icone: '⟋', libelle: 'Ajouter une ligne (clic sur deux postes)' },
    { id: 'poste', icone: '⊕', libelle: 'Ajouter un poste sur un emplacement' },
  ];

  const historique = $derived(app.simulation.historique);
  const suggestions = $derived(
    app.simulation.outil === 'poste' && app.simulation.recherche.trim() && app.reseauBase
      ? rechercherEmplacements(
          emplacementsLibres(app.reseauBase, historique.present),
          app.simulation.recherche,
        ).slice(0, MAX_SUGGESTIONS)
      : [],
  );

  function surToucheRecherche(evenement: KeyboardEvent) {
    if (evenement.key === 'Enter' && suggestions.length) {
      evenement.preventDefault();
      ajouterPosteSurEmplacement(suggestions[0].id);
    } else if (evenement.key === 'Escape') {
      app.simulation.recherche = '';
    }
  }
  $effect(() => {
    if (!app.simulation.message) return;
    const minuterie = setTimeout(effacerMessageSimulation, DUREE_MESSAGE_MS);
    return () => clearTimeout(minuterie);
  });

  function raccourcis(evenement: KeyboardEvent) {
    const cible = evenement.target;
    if (cible instanceof HTMLInputElement || cible instanceof HTMLTextAreaElement) return;
    const touche = evenement.key.toLowerCase();
    if (evenement.key === 'Escape') {
      app.simulation.posteEnAttente = null;
    } else if ((evenement.ctrlKey || evenement.metaKey) && touche === 'z') {
      evenement.preventDefault();
      if (evenement.shiftKey) retablirSimulation();
      else annulerSimulation();
    } else if ((evenement.ctrlKey || evenement.metaKey) && touche === 'y') {
      evenement.preventDefault();
      retablirSimulation();
    }
  }
</script>

<svelte:window onkeydown={raccourcis} />

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="outils" onclick={(e) => e.stopPropagation()}>
  <div class="barre" role="toolbar" aria-label="Outils de simulation">
    {#each outils as outil (outil.id)}
      <button
        class:actif={app.simulation.outil === outil.id}
        aria-pressed={app.simulation.outil === outil.id}
        data-infobulle={outil.libelle}
        aria-label={outil.libelle}
        onclick={() => choisirOutil(outil.id)}
      >
        {#if outil.id === 'catastrophe'}
          <svg
            viewBox="0 0 24 24"
            width="20"
            height="20"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path
              d="M18 18.2h.2a4.8 4.8 0 0 0 .4-9.6 6.5 6.5 0 0 0-12.4 1.8A4.2 4.2 0 0 0 6 18.2h1"
            />
            <path d="m13 12.5-3 4h4l-3 5" />
          </svg>
        {:else}
          {outil.icone}
        {/if}
      </button>
    {/each}
    <span class="separateur" aria-hidden="true"></span>
    <button
      data-infobulle="Annuler (Ctrl+Z)"
      aria-label="Annuler la dernière action"
      disabled={!peutAnnuler(historique)}
      onclick={annulerSimulation}>↶</button
    >
    <button
      data-infobulle="Rétablir (Ctrl+Y)"
      aria-label="Rétablir l'action annulée"
      disabled={!peutRetablir(historique)}
      onclick={retablirSimulation}>↷</button
    >
  </div>
  {#if app.simulation.outil === 'poste' && app.reseauBase?.emplacements.length}
    <div class="recherche">
      <input
        type="search"
        placeholder="Rechercher une commune…"
        aria-label="Rechercher une commune où créer un poste"
        bind:value={app.simulation.recherche}
        onkeydown={surToucheRecherche}
      />
      {#if suggestions.length}
        <ul role="listbox" aria-label="Communes correspondantes">
          {#each suggestions as commune (commune.id)}
            <li role="option" aria-selected="false">
              <button onclick={() => ajouterPosteSurEmplacement(commune.id)}>
                <span>{commune.nom}</span>
                {#if commune.population !== null}
                  <small>{commune.population.toLocaleString('fr-FR')} hab.</small>
                {/if}
              </button>
            </li>
          {/each}
        </ul>
      {:else if app.simulation.recherche.trim()}
        <p class="vide">Aucune commune libre ne correspond.</p>
      {/if}
    </div>
  {/if}
  {#if app.simulation.outil === 'catastrophe'}
    {@const choisi = typeCatastropheChoisi()}
    <div class="catastrophe" role="group" aria-label="Catastrophe naturelle">
      <div class="types">
        {#each app.config?.regles_simulation.catastrophes ?? [] as type (type.id)}
          <button
            class:actif={choisi?.id === type.id}
            aria-pressed={choisi?.id === type.id}
            style:--couleur={type.couleur}
            title={type.description}
            onclick={() => choisirTypeCatastrophe(type.id)}>{type.libelle}</button
          >
        {/each}
      </div>
      {#if choisi}
        <label class="rayon">
          <span>Rayon de la zone : <strong>{app.simulation.catastrophe.rayonKm} km</strong></span>
          <input
            type="range"
            min={choisi.rayon_km_min}
            max={choisi.rayon_km_max}
            step="1"
            bind:value={app.simulation.catastrophe.rayonKm}
          />
        </label>
      {/if}
    </div>
  {/if}
  {#if app.simulation.message}
    <p class="refus" role="alert">
      <span aria-hidden="true">⛔</span>
      {app.simulation.message}
      <button class="fermer" aria-label="Fermer le message" onclick={effacerMessageSimulation}
        >×</button
      >
    </p>
  {/if}
</div>

<style>
  .outils {
    position: absolute;
    top: 12px;
    left: 12px;
    z-index: 5;
    display: grid;
    gap: 6px;
    justify-items: start;
    max-width: min(440px, calc(100% - 24px));
  }
  .barre {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 2px;
    padding: 4px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: 12px;
    box-shadow: var(--ombre-flottante);
  }
  .barre button {
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    padding: 0;
    font-size: 17px;
    line-height: 1;
    border-radius: 9px;
    background: transparent;
    color: var(--encre);
  }
  .barre button:hover:not(:disabled) {
    background: var(--accent-clair);
    color: var(--accent-texte);
  }
  .barre button svg {
    display: block;
  }
  /* Nom de l'outil au survol (ou au focus clavier), sous le bouton. */
  .barre button[data-infobulle] {
    position: relative;
  }
  .barre button[data-infobulle]::after {
    content: attr(data-infobulle);
    position: absolute;
    top: calc(100% + 8px);
    left: 0;
    z-index: 10;
    padding: 4px 9px;
    border-radius: 6px;
    background: var(--edf-bleu-nuit);
    color: #ffffff;
    font-size: 12px;
    font-weight: 600;
    line-height: 1.3;
    white-space: nowrap;
    box-shadow: var(--ombre-flottante);
    pointer-events: none;
    opacity: 0;
    transform: translateY(-3px);
    transition:
      opacity 120ms ease,
      transform 120ms ease;
  }
  .barre button[data-infobulle]:hover::after,
  .barre button[data-infobulle]:focus-visible::after {
    opacity: 1;
    transform: none;
    transition-delay: 200ms;
  }
  .barre button.actif,
  .barre button.actif:hover {
    background: var(--comparaison);
    border-color: var(--comparaison);
    color: #fff;
    box-shadow: 0 4px 10px -4px rgb(106 76 226 / 0.7);
  }
  .barre button:disabled {
    opacity: 0.35;
    cursor: default;
  }
  .separateur {
    width: 1px;
    align-self: stretch;
    margin: 4px 4px;
    background: var(--bordure);
  }
  p {
    margin: 0;
    padding: 6px 10px;
    border-radius: 10px;
    font-size: 12px;
    background: color-mix(in srgb, var(--surface) 94%, transparent);
    border: 1px solid var(--bordure);
    border-left: 3px solid var(--comparaison);
    box-shadow: var(--ombre-douce);
    backdrop-filter: blur(6px);
  }
  .recherche {
    width: 300px;
    max-width: 100%;
    display: grid;
    gap: 2px;
  }
  .recherche input {
    width: 100%;
    padding: 6px 10px;
    border: 1px solid var(--bordure);
    border-radius: 8px;
    background: var(--surface);
    color: var(--encre);
    box-shadow: 0 2px 6px rgb(0 0 0 / 0.12);
  }
  .recherche ul {
    list-style: none;
    margin: 0;
    padding: 2px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: 8px;
    box-shadow: 0 2px 6px rgb(0 0 0 / 0.12);
  }
  @media (max-width: 600px) {
    .outils {
      inset-inline: 8px;
      max-width: none;
    }
    .recherche ul {
      max-height: 30dvh;
      overflow: auto;
    }
  }
  .recherche li button {
    width: 100%;
    display: flex;
    justify-content: space-between;
    gap: 8px;
    padding: 4px 8px;
    border: none;
    border-radius: 6px;
    background: none;
    color: var(--encre);
    text-align: left;
    cursor: pointer;
  }
  .recherche li button:hover,
  .recherche li button:focus-visible {
    background: var(--accent-clair);
  }
  .recherche small {
    color: var(--encre-secondaire);
  }
  .catastrophe {
    display: grid;
    gap: 6px;
    width: 340px;
    max-width: 100%;
    padding: 8px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: 8px;
    box-shadow: 0 2px 6px rgb(0 0 0 / 0.12);
    font-size: 12px;
  }
  .types {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .types button {
    padding: 3px 8px;
    font-size: 12px;
    border: 2px solid var(--couleur);
    background: var(--surface);
    color: var(--encre);
  }
  .types button.actif {
    background: var(--couleur);
    color: #fff;
  }
  .rayon {
    display: grid;
    gap: 2px;
  }
  .rayon input {
    width: 100%;
  }
  .refus {
    display: flex;
    gap: 6px;
    align-items: flex-start;
    border-color: #f2b8b8;
    border-left-color: #dc3c3d;
    color: var(--encre);
    animation: apparition 160ms ease-out;
  }
  .fermer {
    margin-left: auto;
    padding: 0 6px;
    border: none;
    background: none;
    color: var(--encre-secondaire);
    font-size: 16px;
    cursor: pointer;
  }
</style>
