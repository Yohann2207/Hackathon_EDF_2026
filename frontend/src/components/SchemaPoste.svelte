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
  const fondSchema = $derived(preferences.theme === 'sombre' ? '#1b232c' : '#ffffff');
  const encreSchema = $derived(preferences.theme === 'sombre' ? '#edf2f7' : '#1f2937');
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
      : '#3d4b5c';
  }
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && fermer()} />

{#if app.posteDetaille}
  <div class="voile" role="presentation" onclick={fermer}></div>
  <div class="fenetre panneau" role="dialog" aria-modal="true" aria-label="Sous-schéma du poste">
    <button class="fermer" onclick={fermer} aria-label="Fermer">×</button>
    {#if erreur}
      <p>{erreur}</p>
    {:else if !schema}
      <p class="discret">Chargement…</p>
    {:else}
      <h3>{schema.poste.nom} — {schema.type_libelle}</h3>
      <p class="discret">Situation du {formaterDateHeure(schema.instant)}</p>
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
    background: rgba(15, 23, 42, 0.35);
    z-index: 30;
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
    box-shadow: var(--ombre);
  }
  h3 {
    margin: 0 24px 4px 0;
  }
  h4 {
    font-size: 12px;
    color: var(--encre-secondaire);
  }
  .fermer {
    position: absolute;
    top: 8px;
    right: 8px;
    min-width: 36px;
    min-height: 36px;
    border: none;
    font-size: 20px;
    line-height: 1;
  }
</style>
