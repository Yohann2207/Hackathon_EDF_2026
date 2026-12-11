<!--
  Vue 3D plein écran de la Corse (onglet Exploration) : relief IGN drapé de la photographie
  aérienne, postes lumineux selon leur puissance, lignes parcourues dans le sens du courant ;
  situation réelle ou simulation sauvegardée.

  Aucun écran noir ni carte « en construction » : la scène est entièrement préparée hors de
  la vue (données, photographie, compilation, première image) pendant qu'un engrenage tourne
  au-dessus de l'application, puis elle se dévoile en cercle depuis le bouton et la caméra
  bascule de la vue de dessus vers une vue inclinée. Échap ou ✕ pour fermer.
-->
<script lang="ts">
  import { onDestroy, onMount } from 'svelte';
  import { messageErreur } from '../lib/api';
  import { precharger3d } from '../lib/prechargement3d';
  import type { Scene3D, Survol } from '../lib/scene3d';
  import { formaterDateHeure } from '../lib/temps';
  import type { Carte3D } from '../lib/types';

  interface Props {
    /** Instant affiché sur la frise (« AAAA-MM-JJTHH:MM »). */
    instant: string;
    /** Simulation sauvegardée à afficher (sinon : situation réelle). */
    scenario?: number | null;
    onfermer: () => void;
  }

  let { instant, scenario = null, onfermer }: Props = $props();

  let fenetre: HTMLDivElement | undefined = $state();
  let toile: HTMLDivElement | undefined = $state();
  let donnees = $state<Carte3D | null>(null);
  let erreur = $state<string | null>(null);
  let revelee = $state(false);
  let survol = $state<Survol | null>(null);
  let rotation = $state(false);
  let pleinEcran = $state(false);
  let scene: Scene3D | null = null;
  let detruite = false;

  const sources = $derived(donnees?.postes.filter((p) => p.source).length ?? 0);
  const flux = $derived(donnees?.lignes.filter((l) => l.en_service && l.transit_mw).length ?? 0);
  const coupees = $derived(donnees?.lignes.filter((l) => !l.en_service).length ?? 0);
  const ajouts = $derived(
    (donnees?.postes.filter((p) => p.simule).length ?? 0) +
      (donnees?.lignes.filter((l) => l.simule).length ?? 0),
  );

  onMount(async () => {
    try {
      const { donnees: reponse, module } = await precharger3d(instant, scenario);
      if (detruite || !toile) return;
      donnees = reponse;
      scene = new module.Scene3D(toile, reponse, (s) => (survol = s));
      await scene.preparer(); // photographie, compilation, première image : hors de la vue
      if (detruite) return;
      revelee = true;
      scene.demarrer();
    } catch (e) {
      erreur = messageErreur(e);
    }
  });

  onDestroy(() => {
    detruite = true;
    scene?.detruire();
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
  });

  function basculerRotation() {
    rotation = !rotation;
    if (scene) scene.rotationAuto = rotation;
  }

  async function basculerPleinEcran() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await fenetre?.requestFullscreen();
    } catch {
      // Plein écran refusé par le navigateur : la vue occupe déjà toute la fenêtre.
    }
  }

  function auClavier(evenement: KeyboardEvent) {
    if (evenement.key === 'Escape' && !document.fullscreenElement) onfermer();
  }
</script>

<svelte:window onkeydown={auClavier} />
<svelte:document onfullscreenchange={() => (pleinEcran = !!document.fullscreenElement)} />

{#if !revelee}
  <div class="preparation" role="status" aria-live="polite">
    {#if erreur}
      <p class="erreur">{erreur}</p>
      <button onclick={onfermer}>Fermer</button>
    {:else}
      <svg class="engrenage" viewBox="0 0 24 24" aria-hidden="true">
        <path
          d="M12 8.6a3.4 3.4 0 1 0 0 6.8 3.4 3.4 0 0 0 0-6.8Zm8.2 4.7 1.7 1.3-2 3.4-2-.8a7.5 7.5 0 0 1-1.9 1.1l-.3 2.1h-3.9l-.3-2.1a7.5 7.5 0 0 1-1.9-1.1l-2 .8-2-3.4 1.7-1.3a7.6 7.6 0 0 1 0-2.6L3.6 9.4l2-3.4 2 .8a7.5 7.5 0 0 1 1.9-1.1l.3-2.1h3.9l.3 2.1a7.5 7.5 0 0 1 1.9 1.1l2-.8 2 3.4-1.7 1.3a7.6 7.6 0 0 1 0 2.6Z"
        />
      </svg>
      <p>Préparation de la vue 3D…</p>
    {/if}
  </div>
{/if}

<div
  class="vue3d"
  class:revelee
  bind:this={fenetre}
  role="dialog"
  aria-modal="true"
  aria-hidden={!revelee}
  aria-label="Vue 3D du réseau sur le relief de la Corse"
>
  <div class="toile" bind:this={toile}></div>

  <header class="titre">
    <h2>Corse · réseau HTB en 3D</h2>
    {#if donnees?.scenario}
      <p class="simulation">Simulation « {donnees.scenario} » — {ajouts} ouvrage(s) ajouté(s)</p>
    {/if}
    <p>{formaterDateHeure(donnees?.instant ?? instant)}</p>
    {#if donnees}
      <p class="chiffres">
        {donnees.postes.length} postes · {sources} sources · {flux} lignes en charge{#if coupees}
          · <span class="coupe">{coupees} hors service</span>{/if}
      </p>
      {#if donnees.transits_de_reference}
        <p class="note">
          Sens du courant : mesures du {formaterDateHeure(donnees.transits_de_reference)} (même jour,
          même heure, dernière année mesurée).
        </p>
      {/if}
    {/if}
  </header>

  <div class="actions">
    <button class:actif={rotation} onclick={basculerRotation} aria-pressed={rotation}>
      ⟳ Rotation
    </button>
    <button
      onclick={basculerPleinEcran}
      aria-pressed={pleinEcran}
      title={pleinEcran ? 'Quitter le plein écran' : 'Plein écran'}>⛶</button
    >
    <button onclick={onfermer} aria-label="Fermer la vue 3D (Échap)">✕</button>
  </div>

  <ul class="legende" aria-label="Légende">
    <li><span class="point coupe"></span>Alerte : poste hors tension, ligne hors service</li>
    <li><span class="point source"></span>Source (centrale, interconnexion)</li>
    <li>
      <span class="point poste"></span>Poste alimenté (halo un peu plus grand s'il consomme plus)
    </li>
    {#if ajouts}
      <li><span class="point simule"></span>Ouvrage ajouté par la simulation</li>
    {/if}
    <li><span class="trait"></span>Particules : sens et intensité du courant</li>
    <li class="aide">Glisser : tourner · clic droit : déplacer · molette : zoomer</li>
  </ul>

  <p class="sources">
    Relief et photographie aérienne : IGN (RGE ALTI®, BD ORTHO®) · Licence Ouverte · relief ×3,2
  </p>

  {#if survol}
    <div class="info" style:left="{survol.x + 14}px" style:top="{survol.y + 14}px">
      <strong>{survol.poste.nom}</strong>
      <span
        >{survol.poste.source ? 'Source' : 'Poste'}{survol.poste.alimente
          ? ''
          : ' · hors tension'}</span
      >
      {#if survol.poste.puissance_mw !== null}
        <span
          >{survol.poste.puissance_mw.toLocaleString('fr-FR')} MW {survol.poste.source
            ? 'injectés'
            : 'consommés'}</span
        >
      {/if}
    </div>
  {/if}
</div>

<style>
  .vue3d {
    position: fixed;
    inset: 0;
    z-index: 1000;
    background: #2b5583;
    color: #eaf2ff;
    overflow: hidden;
    /* Préparée hors de la vue : présente (la carte graphique calcule) mais invisible. */
    opacity: 0;
    pointer-events: none;
  }
  .vue3d.revelee {
    opacity: 1;
    pointer-events: auto;
    /* Dévoilement : un cercle qui grandit depuis le bouton, en bas à gauche. */
    animation: ouverture 1100ms cubic-bezier(0.65, 0, 0.25, 1) both;
  }
  @keyframes ouverture {
    from {
      clip-path: circle(0% at 9% 92%);
    }
    to {
      clip-path: circle(150% at 9% 92%);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .vue3d.revelee {
      animation: none;
    }
    .engrenage {
      animation: none !important;
    }
  }
  /* Pendant la préparation : l'application reste visible, un engrenage tourne. */
  .preparation {
    position: fixed;
    left: 50%;
    top: 50%;
    z-index: 1001;
    transform: translate(-50%, -50%);
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 14px 20px;
    border-radius: 999px;
    background: rgb(6 20 48 / 0.82);
    backdrop-filter: blur(8px);
    color: #eaf2ff;
    box-shadow: 0 12px 36px -10px rgb(0 26 112 / 0.6);
    animation: apparition 220ms ease-out both;
  }
  .preparation p {
    margin: 0;
    font-weight: 600;
    letter-spacing: 0.02em;
  }
  .preparation .erreur {
    color: #ffb4b4;
  }
  .preparation button {
    border: 1px solid rgb(255 255 255 / 0.3);
    border-radius: 999px;
    background: transparent;
    color: inherit;
    padding: 4px 12px;
    cursor: pointer;
  }
  .engrenage {
    width: 26px;
    height: 26px;
    fill: #9ff7ff;
    animation: rotation 1.1s linear infinite;
  }
  @keyframes rotation {
    to {
      transform: rotate(360deg);
    }
  }
  @keyframes apparition {
    from {
      opacity: 0;
      transform: translate(-50%, -50%) scale(0.92);
    }
  }
  .toile {
    position: absolute;
    inset: 0;
  }
  .toile :global(canvas) {
    display: block;
  }
  .titre,
  .actions,
  .legende,
  .sources,
  .info {
    position: absolute;
    backdrop-filter: blur(10px);
    background: rgb(6 14 32 / 0.55);
    border: 1px solid rgb(159 247 255 / 0.18);
    border-radius: 12px;
  }
  .titre {
    top: 18px;
    left: 18px;
    padding: 12px 16px;
    max-width: 420px;
  }
  .titre h2 {
    margin: 0 0 2px;
    font-size: 19px;
    letter-spacing: 0.04em;
    color: #ffffff;
  }
  .titre p {
    margin: 2px 0;
    font-size: 13px;
    color: #b8cbe6;
  }
  .chiffres {
    font-variant-numeric: tabular-nums;
  }
  .note {
    font-size: 12px !important;
    color: #8ea6c8 !important;
  }
  .coupe {
    color: #ff7b7b;
  }
  .actions {
    top: 18px;
    right: 18px;
    display: flex;
    gap: 6px;
    padding: 6px;
  }
  .actions button {
    min-width: 38px;
    height: 34px;
    padding: 0 12px;
    border: 1px solid rgb(159 247 255 / 0.25);
    border-radius: 8px;
    background: transparent;
    color: #eaf2ff;
    font-size: 14px;
    cursor: pointer;
  }
  .actions button:hover,
  .actions button:focus-visible {
    background: rgb(159 247 255 / 0.12);
  }
  .actions button.actif {
    background: rgb(159 247 255 / 0.22);
    border-color: #9ff7ff;
  }
  .legende {
    left: 18px;
    bottom: 18px;
    margin: 0;
    padding: 10px 14px;
    list-style: none;
    display: grid;
    gap: 5px;
    font-size: 12.5px;
    color: #d3e2f7;
  }
  .legende li {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .legende .aide {
    margin-top: 4px;
    color: #8ea6c8;
  }
  .point {
    width: 11px;
    height: 11px;
    border-radius: 50%;
  }
  .point.source {
    background: #ffb347;
    box-shadow: 0 0 10px #ffb347;
  }
  .point.poste {
    background: #7fe8ff;
    box-shadow: 0 0 10px #7fe8ff;
  }
  .point.simule {
    background: #c9a2ff;
    box-shadow: 0 0 10px #c9a2ff;
  }
  .simulation {
    color: #d9c2ff !important;
    font-weight: 600;
  }
  .point.coupe {
    background: #ff4d4d;
    box-shadow: 0 0 10px #ff4d4d;
  }
  .trait {
    width: 18px;
    height: 3px;
    border-radius: 2px;
    background: linear-gradient(90deg, transparent, #9ff7ff, transparent);
    box-shadow: 0 0 8px #9ff7ff;
  }
  .sources {
    right: 18px;
    bottom: 18px;
    margin: 0;
    padding: 6px 10px;
    font-size: 11px;
    color: #8ea6c8;
  }
  .info {
    display: grid;
    gap: 2px;
    padding: 8px 12px;
    font-size: 13px;
    pointer-events: none;
  }
  .info strong {
    font-size: 14px;
  }
</style>
