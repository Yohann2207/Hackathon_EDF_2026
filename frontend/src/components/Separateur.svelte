<!--
  Poignée de redimensionnement entre la carte et un panneau latéral (comme dans VS Code) :
  glisser pour élargir ou rétrécir le panneau, double-clic pour revenir à la largeur
  initiale ; au clavier, flèches gauche / droite, Début / Fin pour les bornes.
-->
<script lang="ts">
  import {
    LIMITES,
    PAS_CLAVIER,
    definirLargeur,
    enregistrerDisposition,
    largeurs,
    reinitialiserLargeur,
    type Cote,
  } from '../lib/disposition.svelte';

  interface Props {
    /** Panneau redimensionné par cette poignée. */
    cote: Cote;
  }

  let { cote }: Props = $props();

  let depart: { x: number; largeur: number; disponible: number } | null = $state(null);

  /** Sens : tirer vers la droite élargit le panneau de gauche et rétrécit celui de droite. */
  const sens = $derived(cote === 'gauche' ? 1 : -1);

  function largeurDisponible(element: HTMLElement): number {
    return element.parentElement?.getBoundingClientRect().width ?? window.innerWidth;
  }

  function commencer(evenement: PointerEvent) {
    if (evenement.button !== 0) return;
    const element = evenement.currentTarget as HTMLElement;
    element.setPointerCapture(evenement.pointerId);
    depart = {
      x: evenement.clientX,
      largeur: largeurs[cote],
      disponible: largeurDisponible(element),
    };
    evenement.preventDefault();
  }

  function deplacer(evenement: PointerEvent) {
    if (!depart) return;
    const largeur = depart.largeur + sens * (evenement.clientX - depart.x);
    definirLargeur(cote, largeur, depart.disponible);
  }

  function terminer() {
    if (!depart) return;
    depart = null;
    enregistrerDisposition();
  }

  function auClavier(evenement: KeyboardEvent) {
    const element = evenement.currentTarget as HTMLElement;
    const disponible = largeurDisponible(element);
    const touches: Record<string, number> = {
      ArrowLeft: largeurs[cote] - sens * PAS_CLAVIER,
      ArrowRight: largeurs[cote] + sens * PAS_CLAVIER,
      Home: LIMITES[cote].min,
      End: LIMITES[cote].max,
    };
    if (!(evenement.key in touches)) return;
    evenement.preventDefault();
    definirLargeur(cote, touches[evenement.key], disponible);
    enregistrerDisposition();
  }
</script>

<!-- Un séparateur focalisable avec aria-valuenow est un widget interactif (ARIA) : le
     clavier et la souris le pilotent ; Svelte le classe à tort parmi les éléments inertes. -->
<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
<div
  class="separateur"
  class:actif={depart !== null}
  role="separator"
  tabindex="0"
  aria-orientation="vertical"
  aria-label="Largeur du panneau {cote === 'gauche' ? 'de gauche' : 'de droite'}"
  aria-valuemin={LIMITES[cote].min}
  aria-valuemax={LIMITES[cote].max}
  aria-valuenow={largeurs[cote]}
  title="Glisser pour redimensionner · double-clic : largeur initiale"
  onpointerdown={commencer}
  onpointermove={deplacer}
  onpointerup={terminer}
  onpointercancel={terminer}
  ondblclick={() => reinitialiserLargeur(cote)}
  onkeydown={auClavier}
></div>

<style>
  .separateur {
    position: relative;
    width: 8px;
    cursor: col-resize;
    touch-action: none;
    outline: none;
  }
  /* Trait fin au repos, plus visible au survol, au glisser ou au focus clavier. */
  .separateur::after {
    content: '';
    position: absolute;
    top: 0;
    bottom: 0;
    left: 3px;
    width: 2px;
    border-radius: 1px;
    background: transparent;
    transition: background 120ms ease;
  }
  .separateur:hover::after,
  .separateur:focus-visible::after,
  .separateur.actif::after {
    background: var(--accent);
  }
</style>
