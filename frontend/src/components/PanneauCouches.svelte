<!--
  Interrupteurs des couches du schéma (liste, libellés et visibilité initiale : couches.yaml).
  Chaque couche connue a une petite icône ; une couche ajoutée à la configuration prend
  l'icône par défaut, sans changer le code.
-->
<script lang="ts">
  import { app, planifierRafraichissement } from '../lib/etat.svelte';

  /** Icônes des couches connues (tracés SVG 24 × 24, trait). */
  const ICONES: Record<string, string> = {
    lignes: 'M3 17 9 9l5 5 7-9',
    postes: 'M12 7.5a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9Z',
    noms: 'M4 18 9 6l5 12M5.8 14h6.4M15 18v-6m0 0a3 3 0 1 1 6 0v6',
    transformateurs: 'M9 12a4 4 0 1 1 0 .01M15 12a4 4 0 1 1 0 .01M2 12h3M19 12h3',
    transits: 'M3 12h14m0 0-4-4m4 4-4 4M21 6v12',
    risques: 'M12 3 2 20h20L12 3Zm0 6v5m0 3v.5',
    fond: 'M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Zm0 0v14m6-12v14',
    hta: 'M3 12h2m3 0h2m3 0h2m3 0h2M3 7h18M3 17h18',
    production:
      'M12 3v2m0 14v2M5 12H3m18 0h-2M6.3 6.3 4.9 4.9m14.2 14.2-1.4-1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z',
  };
  const ICONE_DEFAUT = 'M4 7l8-4 8 4-8 4-8-4Zm0 5 8 4 8-4M4 17l8 4 8-4';

  const lignesSansPosition = $derived(
    app.reseau?.lignes.filter((ligne) => ligne.trace.length === 0).length ?? 0,
  );
</script>

{#if app.config}
  <section>
    <h2>Couches</h2>
    <ul>
      {#each app.config.couches as couche (couche.id)}
        <li>
          <label title={couche.description} class:active={app.couches[couche.id]}>
            <svg class="icone" viewBox="0 0 24 24" aria-hidden="true">
              <path d={ICONES[couche.id] ?? ICONE_DEFAUT} />
            </svg>
            <span class="libelle">{couche.libelle}</span>
            <input
              type="checkbox"
              role="switch"
              bind:checked={app.couches[couche.id]}
              onchange={() => couche.id === 'transits' && planifierRafraichissement()}
            />
            <span class="interrupteur" aria-hidden="true"><span></span></span>
          </label>
        </li>
      {/each}
    </ul>
    {#if app.reseau?.fond_carte}
      <p class="discret">Les liaisons sont dessinées entre les postes d’après le classeur.</p>
      {#if lignesSansPosition === 1}
        <p class="discret">
          Une liaison est absente de la carte faute de coordonnées à une extrémité.
        </p>
      {:else if lignesSansPosition > 1}
        <p class="discret">
          {lignesSansPosition} liaisons sans coordonnées complètes sont absentes de la carte.
        </p>
      {/if}
    {/if}
  </section>
{/if}

<style>
  section h2 {
    margin-top: 0;
  }
  ul {
    list-style: none;
    margin: 0 -6px;
    padding: 0;
    display: grid;
    gap: 1px;
  }
  label {
    position: relative;
    display: flex;
    gap: 10px;
    align-items: center;
    padding: 6px 6px;
    border-radius: var(--rayon-moyen);
    cursor: pointer;
    color: var(--encre-secondaire);
    transition:
      background-color var(--transition),
      color var(--transition);
  }
  label:hover {
    background: var(--surface-2);
  }
  label.active {
    color: var(--encre);
  }
  .icone {
    width: 18px;
    height: 18px;
    flex: 0 0 auto;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
    opacity: 0.7;
  }
  label.active .icone {
    stroke: var(--accent-texte);
    opacity: 1;
  }
  .libelle {
    flex: 1;
    min-width: 0;
    font-weight: 500;
  }
  /* Interrupteur : la case native reste accessible (clavier, lecteur d'écran). */
  input {
    position: absolute;
    width: 1px;
    height: 1px;
    opacity: 0;
  }
  .interrupteur {
    display: inline-flex;
    flex: 0 0 auto;
    width: 30px;
    height: 18px;
    align-items: center;
    padding: 2px;
    background: var(--bordure-forte);
    border-radius: 999px;
    transition: background var(--transition);
  }
  .interrupteur span {
    width: 14px;
    height: 14px;
    background: #ffffff;
    border-radius: 50%;
    box-shadow: 0 1px 2px rgb(0 0 0 / 0.25);
    transition: transform var(--transition);
  }
  input:checked + .interrupteur {
    background: var(--accent);
  }
  input:checked + .interrupteur span {
    transform: translateX(12px);
  }
  input:focus-visible + .interrupteur {
    outline: 2px solid var(--accent-hover);
    outline-offset: 2px;
  }
  p {
    margin: 8px 0 0;
    line-height: 1.35;
  }
</style>
