<!--
  Page principale : en-tête, frise temporelle, puis trois colonnes (couches et outils,
  schéma, panneau du mode courant). La logique et les appels à l'API sont dans lib/etat.svelte.ts.
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import BarreOutils from './components/BarreOutils.svelte';
  import Connexion from './components/Connexion.svelte';
  import EnTete from './components/EnTete.svelte';
  import FormulaireLigne from './components/FormulaireLigne.svelte';
  import FormulairePoste from './components/FormulairePoste.svelte';
  import FriseTemporelle from './components/FriseTemporelle.svelte';
  import OutilsCarte from './components/OutilsCarte.svelte';
  import Legende from './components/Legende.svelte';
  import PanneauAlertes from './components/PanneauAlertes.svelte';
  import PanneauComparaison from './components/PanneauComparaison.svelte';
  import PanneauCouches from './components/PanneauCouches.svelte';
  import PanneauRealimentation from './components/PanneauRealimentation.svelte';
  import PanneauSimulation from './components/PanneauSimulation.svelte';
  import PanneauSystemeElectrique from './components/PanneauSystemeElectrique.svelte';
  import PopupDetails from './components/PopupDetails.svelte';
  import Schema from './components/Schema.svelte';
  import SchemaPoste from './components/SchemaPoste.svelte';
  import Separateur from './components/Separateur.svelte';
  import { chargerDisposition, largeurs } from './lib/disposition.svelte';
  import TableauDeBord from './components/TableauDeBord.svelte';
  import {
    ajouterPosteSurEmplacement,
    app,
    chargerCoucheOpenData,
    basculerLigneSimulee,
    basculerPosteHorsTension,
    placerCatastrophe,
    choisirExtremite,
    initialiser,
    planifierRafraichissement,
    retirerPosteSimule,
    scenarioCourant,
    type Selection,
  } from './lib/etat.svelte';
  import { kmParUnite } from './lib/catastrophe';
  import {
    depuisContenu,
    emplacementsLibres,
    etendreReseau,
    rechercherEmplacements,
  } from './lib/scenario';
  import { chargerPreferences, lireElementAuClic } from './lib/accessibilite.svelte';
  import { api, messageErreur } from './lib/api';
  import { formaterDateHeure } from './lib/temps';

  let svgPrincipal = $state<SVGSVGElement | undefined>();
  let sessionVerifiee = $state(false);
  let authentifie = $state(false);
  let erreurSession = $state<string | null>(null);

  onMount(() => {
    chargerPreferences();
    chargerDisposition();
    void verifierSession();
  });

  async function verifierSession() {
    try {
      const session = await api.session();
      authentifie = session.authentifie;
      if (authentifie) await initialiser();
      erreurSession = null;
    } catch (erreur) {
      erreurSession = messageErreur(erreur);
    } finally {
      sessionVerifiee = true;
    }
  }

  async function connecter(username: string, motDePasse: string) {
    await api.connecter(username, motDePasse);
    authentifie = true;
    await initialiser();
  }

  async function deconnecter() {
    try {
      await api.deconnecter();
      authentifie = false;
      app.config = null;
      app.reseau = null;
      app.reseauBase = null;
    } catch (erreur) {
      app.erreur = messageErreur(erreur);
    }
  }

  // Toute modification de l'instant, du mode, du second instant ou du scénario de
  // simulation relance le calcul de la situation (requêtes regroupées et annulables).
  $effect(() => {
    void [
      app.instant,
      app.mode,
      app.comparaison.instant2,
      app.comparaison.scenarioId,
      app.simulation.historique,
    ];
    planifierRafraichissement();
  });

  // Couches open data : chargées à leur première activation.
  $effect(() => {
    if (app.couches.hta) void chargerCoucheOpenData('hta');
    if (app.couches.production) void chargerCoucheOpenData('production');
  });

  const lignesModifiees = $derived(
    new Set(
      app.mode === 'comparaison'
        ? [
            ...(app.comparaison.diff?.changements ?? []).map((c) => c.ligne_id),
            ...(app.comparaison.diff?.lignes_ajoutees ?? []),
          ]
        : [],
    ),
  );

  /** Simulation sauvegardée comparée : réseau étendu de ses ouvrages et leurs identifiants. */
  const scenarioCompare = $derived(
    app.mode === 'comparaison' && app.comparaison.scenario
      ? depuisContenu(app.comparaison.scenario.scenario)
      : null,
  );
  const reseauCompare = $derived(
    scenarioCompare && app.reseauBase ? etendreReseau(app.reseauBase, scenarioCompare) : app.reseau,
  );
  const ajoutsCompares = $derived(
    new Set([
      ...(scenarioCompare?.postesAjoutes.map((p) => p.id) ?? []),
      ...(scenarioCompare?.lignesAjoutees.map((l) => l.id) ?? []),
    ]),
  );
  const coteACote = $derived(
    app.mode === 'comparaison' &&
      (app.comparaison.vue === 'cote-a-cote' || app.comparaison.scenarioId !== null),
  );

  // Lignes à mettre en évidence : modifiées (comparaison) ou composant le chemin de réalimentation.
  const lignesEvidence = $derived.by(() => {
    const proposition = app.realimentation.resultat?.propositions[app.realimentation.choix];
    return proposition
      ? new Set([...lignesModifiees, ...proposition.etapes.map((e) => e.ligne_id)])
      : lignesModifiees;
  });

  const enSimulation = $derived(app.mode === 'simulation');
  /** Identifiants des postes et lignes ajoutés par la simulation. */
  const ajouts = $derived.by(() => {
    const scenario = scenarioCourant();
    return new Set([
      ...scenario.postesAjoutes.map((p) => p.id),
      ...scenario.lignesAjoutees.map((l) => l.id),
    ]);
  });
  /** Zones d'effet des catastrophes du scénario, en unités du schéma. */
  const zonesCatastrophes = $derived.by(() => {
    if (!enSimulation || !app.reseauBase || !app.config) return [];
    const echelle = kmParUnite(app.reseauBase);
    const types = app.config.regles_simulation.catastrophes;
    return scenarioCourant().catastrophes.map((c) => ({
      id: c.id,
      x: c.x,
      y: c.y,
      rayon: c.rayon_km / echelle,
      couleur: types.find((t) => t.id === c.type)?.couleur ?? '#d9480f',
    }));
  });
  const emplacementsProposes = $derived(
    enSimulation && app.simulation.outil === 'poste' && app.reseauBase
      ? rechercherEmplacements(
          emplacementsLibres(app.reseauBase, scenarioCourant()),
          app.simulation.recherche,
        )
      : [],
  );

  /**
   * Un clic sur le schéma : son effet dépend de l'outil de simulation actif. Un clic sur un
   * poste qui n'a pas de sens pour l'outil (couper un poste réel, ajouter un poste) ouvre
   * ses détails, comme en mode sélection.
   */
  function surSelection(cible: Selection) {
    const outil = enSimulation ? app.simulation.outil : 'selection';
    if (outil === 'couper' && cible.type === 'ligne') {
      basculerLigneSimulee(cible.id);
    } else if (outil === 'couper' && ajouts.has(cible.id)) {
      retirerPosteSimule(cible.id);
    } else if (outil === 'hors_tension' && cible.type === 'poste') {
      basculerPosteHorsTension(cible.id);
    } else if (outil === 'ligne' && cible.type === 'poste') {
      choisirExtremite(cible.id);
    } else if (outil === 'selection' || cible.type === 'poste') {
      app.selection = cible;
    }
  }

  function lireElementClique(evenement: MouseEvent): void {
    const element = evenement.target;
    if (!(element instanceof Element)) return;
    lireElementAuClic(element);
  }
</script>

<svelte:document onclick={lireElementClique} />

{#if !sessionVerifiee}
  <main class="accueil">
    <p>{erreurSession ?? 'Vérification de la session…'}</p>
    {#if erreurSession}
      <button
        onclick={() => {
          sessionVerifiee = false;
          void verifierSession();
        }}>Réessayer</button
      >
    {/if}
  </main>
{:else if !authentifie}
  <Connexion onConnect={connecter} />
{:else if !app.config || !app.reseau}
  <main class="accueil">
    <p>{app.erreur ?? 'Chargement du réseau…'}</p>
  </main>
{:else}
  <div class="page" class:mode-visualisation={app.mode === 'visualisation'}>
    <EnTete onDeconnexion={deconnecter} />
    {#if app.mode === 'visualisation'}
      <TableauDeBord config={app.config} reseau={app.reseau} instantInitial={app.instant} />
    {:else}
      <FriseTemporelle />
      <div
        class="corps"
        style:grid-template-columns="{largeurs.gauche}px auto minmax(0, 1fr) auto {largeurs.droite}px"
      >
        <aside class="panneau">
          <PanneauCouches />
          <Legende config={app.config} />
          <BarreOutils svg={svgPrincipal} />
        </aside>
        <Separateur cote="gauche" />

        <!-- Un clic dans le vide referme la fenêtre de détail (Échap au clavier). -->
        <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
        <main class="centre" onclick={() => (app.selection = null)}>
          {#if coteACote}
            <div class="cote-a-cote">
              <figure>
                <figcaption>
                  {app.comparaison.scenario ? 'Situation réelle — ' : ''}{formaterDateHeure(
                    app.instant,
                  )}
                </figcaption>
                <Schema
                  reseau={app.reseau}
                  config={app.config}
                  etat={app.etat}
                  couches={app.couches}
                  lignesEnEvidence={lignesModifiees}
                  titre="Situation au premier instant"
                  bind:svg={svgPrincipal}
                />
              </figure>
              <figure>
                <figcaption>
                  {#if app.comparaison.scenario}
                    Simulation « {app.comparaison.scenario.nom} » — {formaterDateHeure(
                      app.comparaison.scenario.instant,
                    )}
                  {:else}
                    {formaterDateHeure(app.comparaison.instant2)}
                  {/if}
                </figcaption>
                {#if reseauCompare}
                  <Schema
                    reseau={reseauCompare}
                    config={app.config}
                    etat={app.comparaison.etat2}
                    couches={app.couches}
                    lignesEnEvidence={lignesModifiees}
                    ajouts={ajoutsCompares}
                    titre={app.comparaison.scenario
                      ? `Simulation ${app.comparaison.scenario.nom}`
                      : 'Situation au second instant'}
                  />
                {/if}
              </figure>
            </div>
          {:else}
            <Schema
              reseau={app.reseau}
              config={app.config}
              etat={app.etat}
              couches={app.couches}
              transits={app.transits}
              lignesEnEvidence={lignesEvidence}
              selection={app.selection}
              onselection={surSelection}
              outil={enSimulation ? app.simulation.outil : 'selection'}
              ajouts={enSimulation ? ajouts : undefined}
              emplacements={emplacementsProposes}
              posteEnAttente={enSimulation ? app.simulation.posteEnAttente : null}
              onemplacement={ajouterPosteSurEmplacement}
              zones={zonesCatastrophes}
              onfond={placerCatastrophe}
              hta={app.opendata.hta}
              production={app.opendata.production}
              bind:svg={svgPrincipal}
            />
          {/if}
          {#if enSimulation}
            <OutilsCarte />
          {/if}
          {#if app.etat?.simulation}
            <div class="bandeau-simulation">Situation simulée — rien n'est enregistré</div>
          {/if}
        </main>
        <Separateur cote="droite" />

        <aside class="panneau">
          {#if app.mode === 'comparaison'}
            <PanneauComparaison />
          {:else}
            {#if app.mode === 'simulation'}
              <PanneauSimulation />
            {/if}
            <PanneauRealimentation />
            <PanneauAlertes />
            <PanneauSystemeElectrique />
          {/if}
        </aside>
      </div>
      <PopupDetails />
      <FormulairePoste />
      <FormulaireLigne />
      <SchemaPoste />
    {/if}
  </div>
{/if}

<style>
  .accueil {
    display: grid;
    place-items: center;
    height: 100vh;
    color: var(--encre-secondaire);
  }
  .page {
    display: grid;
    grid-template-rows: auto auto 1fr;
    gap: 8px;
    height: 100vh;
    padding: 8px 12px;
  }
  .page.mode-visualisation {
    grid-template-rows: auto minmax(0, 1fr);
  }
  .corps {
    display: grid;
    /* Colonnes (largeurs des panneaux) : style en ligne, réglé par les poignées. */
    min-height: 0;
  }
  aside {
    overflow: auto;
  }
  .centre {
    position: relative;
    min-height: 0;
    overflow: hidden;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
  }
  .cote-a-cote {
    display: grid;
    grid-template-columns: 1fr 1fr;
    height: 100%;
  }
  figure {
    margin: 0;
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    min-height: 0;
    border-right: 1px solid var(--bordure);
  }
  figcaption {
    padding: 6px 10px;
    font-weight: 600;
  }
  .bandeau-simulation {
    position: absolute;
    bottom: 8px;
    left: 50%;
    transform: translateX(-50%);
    background: var(--comparaison);
    color: #fff;
    padding: 4px 12px;
    border-radius: 999px;
    font-size: 12px;
    pointer-events: none;
  }
</style>
