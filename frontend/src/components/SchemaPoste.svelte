<!--
  Fenêtre du sous-schéma unifilaire d'un poste : jeux de barres, départs de lignes (disjoncteur
  plein = fermé, vide = ouvert) et transformateurs. La disposition est calculée par l'API.
-->
<script lang="ts">
  import { preferences } from '../lib/accessibilite.svelte';
  import { api, messageErreur } from '../lib/api';
  import { app } from '../lib/etat.svelte';
  import { styleEtat } from '../lib/couleurs';
  import { formaterDateHeure } from '../lib/temps';
  import type { SchemaPoste } from '../lib/types';
  import ListeContraintes from './ListeContraintes.svelte';

  const TAILLE_DISJONCTEUR = 12;
  const fondSchema = $derived(preferences.theme === 'sombre' ? '#111b33' : '#ffffff');
  const encreSchema = $derived(preferences.theme === 'sombre' ? '#e7edfa' : '#001a70');
  let schema = $state<SchemaPoste | null>(null);
  let erreur = $state<string | null>(null);

  $effect(() => {
    const posteId = app.posteDetaille;
    const instant = app.instant;
    if (!posteId) return;
    schema = null;
    erreur = null;
    api
      .schemaPoste(posteId, instant)
      .then((resultat) => (schema = resultat))
      .catch((e) => (erreur = messageErreur(e)));
  });

  function fermer() {
    app.posteDetaille = null;
  }

  function couleurEtat(etat: string): string {
    return app.config
      ? styleEtat(app.config, etat, preferences.filtreDaltonisme).couleur
      : '#07387a';
  }
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && fermer()} />

{#if app.posteDetaille}
  <div class="voile" role="presentation" onclick={fermer}></div>
  <div class="fenetre" role="dialog" aria-modal="true" aria-label="Sous-schéma du poste">
    <button class="fermer fantome" onclick={fermer} aria-label="Fermer">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
    </button>
    {#if erreur}
      <p>{erreur}</p>
    {:else if !schema}
      <p class="discret chargement">
        <span class="rotation" aria-hidden="true"></span> Chargement…
      </p>
    {:else}
      <p class="surtitre">Sous-schéma unifilaire · {schema.type_libelle}</p>
      <h3>{schema.poste.nom}</h3>
      <p class="discret">
        Situation du {formaterDateHeure(schema.instant)} · disjoncteur plein : fermé, vide : ouvert
      </p>
      <svg
        viewBox="0 0 {schema.largeur} {schema.hauteur}"
        width="100%"
        style:max-height="55vh"
        style:background={fondSchema}
        role="img"
        aria-label="Sous-schéma unifilaire de {schema.poste.nom}"
        font-family="inherit"
        fill={encreSchema}
      >
        {#each schema.barres as barre (barre.tension_kv)}
          <line
            x1={barre.x_debut}
            y1={barre.y}
            x2={barre.x_fin}
            y2={barre.y}
            stroke={encreSchema}
            stroke-width="5"
          />
          <text
            x={barre.x_debut}
            y={barre.y + 18}
            font-size="12"
            fill={preferences.theme === 'sombre' ? '#b0bdca' : '#5c6370'}
            >{barre.tension_kv} kV</text
          >
        {/each}

        {#each schema.transformateurs as transfo (transfo.id)}
          {@const milieu = (transfo.y_primaire + transfo.y_secondaire) / 2}
          <line
            x1={transfo.x}
            y1={transfo.y_primaire}
            x2={transfo.x}
            y2={transfo.y_secondaire}
            stroke={encreSchema}
            stroke-width="2"
          />
          <circle
            cx={transfo.x}
            cy={milieu - 9}
            r="13"
            fill={fondSchema}
            stroke={encreSchema}
            stroke-width="2"
          />
          <circle
            cx={transfo.x}
            cy={milieu + 9}
            r="13"
            fill={fondSchema}
            stroke={encreSchema}
            stroke-width="2"
            fill-opacity="0.6"
          />
          <text x={transfo.x + 18} y={milieu + 4} font-size="11"
            >{transfo.nom} · {transfo.puissance_mva} MVA</text
          >
        {/each}

        {#each schema.departs as depart (depart.ligne_id)}
          {@const couleur = couleurEtat(depart.etat)}
          {@const milieu = (depart.y_barre + depart.y_extremite) / 2}
          <line
            x1={depart.x}
            y1={depart.y_barre}
            x2={depart.x}
            y2={depart.y_extremite}
            stroke={couleur}
            stroke-width="3"
          />
          <rect
            x={depart.x - TAILLE_DISJONCTEUR / 2}
            y={milieu - TAILLE_DISJONCTEUR / 2}
            width={TAILLE_DISJONCTEUR}
            height={TAILLE_DISJONCTEUR}
            fill={depart.en_service ? couleur : fondSchema}
            stroke={couleur}
            stroke-width="2"
          >
            <title>Disjoncteur {depart.en_service ? 'fermé' : 'ouvert'}</title>
          </rect>
          <text
            x={depart.x}
            y={depart.y_extremite - 18}
            font-size="11"
            font-weight="600"
            text-anchor="middle">{depart.ligne_id}</text
          >
          <text
            x={depart.x}
            y={depart.y_extremite - 5}
            font-size="10"
            text-anchor="middle"
            fill={preferences.theme === 'sombre' ? '#b0bdca' : '#5c6370'}
            >→ {depart.vers_poste_nom}</text
          >
        {/each}
      </svg>
      {#if app.config}
        <h4>Contraintes du poste</h4>
        <ListeContraintes
          contraintes={schema.contraintes}
          config={app.config}
          vide="Aucune contrainte."
        />
      {/if}
    {/if}
  </div>
{/if}

<style>
  .voile {
    position: fixed;
    inset: 0;
    background: rgb(0 15 60 / 0.45);
    backdrop-filter: blur(2px);
    z-index: 30;
    animation: fondu 160ms ease-out;
  }
  @keyframes fondu {
    from {
      opacity: 0;
    }
  }
  .fenetre {
    position: fixed;
    z-index: 31;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    width: min(880px, calc(100vw - 24px));
    max-height: 90dvh;
    overflow: auto;
    padding: 20px 22px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-top: 4px solid var(--edf-orange);
    border-radius: var(--rayon);
    box-shadow: var(--ombre);
  }
  .surtitre {
    margin: 0 40px 2px 0;
    font-size: 12px;
    font-weight: 600;
    color: var(--encre-secondaire);
  }
  h3 {
    margin: 0 40px 4px 0;
    font-size: 20px;
    color: var(--titre-panneau);
  }
  h3 + .discret {
    margin: 0 0 12px;
  }
  svg[role='img'] {
    border: 1px solid var(--bordure);
    border-radius: var(--rayon-moyen);
  }
  h4 {
    margin: 16px 0 8px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--encre-secondaire);
  }
  .chargement {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .fermer {
    position: absolute;
    top: 12px;
    right: 12px;
    width: 34px;
    height: 34px;
    padding: 0;
  }
  .fermer svg {
    width: 18px;
    height: 18px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
  }
</style>
