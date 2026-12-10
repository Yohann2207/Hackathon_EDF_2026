<!--
  Page principale : en-tête, frise temporelle, puis trois colonnes (couches et outils,
  schéma, panneau du mode courant). La logique et les appels à l'API sont dans lib/etat.svelte.ts.
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import BarreOutils from './components/BarreOutils.svelte';
  import Connexion from './components/Connexion.svelte';
  import CopieLocale from './components/CopieLocale.svelte';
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
    changerMode,
    initialiser,
    planifierRafraichissement,
    retirerPosteSimule,
    scenarioCourant,
    viderSession,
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
  import {
    accesLocal,
    copieEnMemoire,
    initialiserAccesLocal,
    supprimerCopie,
    verrouillerCopie,
  } from './lib/accesLocal.svelte';
  import { formaterDateHeure } from './lib/temps';

  let svgPrincipal = $state<SVGSVGElement | undefined>();
  let sessionVerifiee = $state(false);
  let authentifie = $state(false);
  let erreurSession = $state<string | null>(null);
  let verificationEnCours = $state(false);
  let compact = $state(false);
  let outilsOuverts = $state(false);
  let situationOuverte = $state(false);

  onMount(() => {
    chargerPreferences();
    chargerDisposition();
    initialiserAccesLocal();
    void verifierSession();
    const format = window.matchMedia('(max-width: 1050px)');
    const ajuster = () => (compact = format.matches);
    ajuster();
    format.addEventListener('change', ajuster);
    return () => format.removeEventListener('change', ajuster);
  });

  async function verifierSession() {
    if (verificationEnCours) return;
    verificationEnCours = true;
    try {
      const session = await api.session();
      authentifie = session.authentifie;
      if (authentifie) await initialiser();
      else {
        verrouillerCopie();
        viderSession();
      }
      erreurSession = null;
    } catch (erreur) {
      if (accesLocal.horsConnexion && copieEnMemoire()) {
        await ouvrirCopieLocale();
      } else {
        erreurSession = messageErreur(erreur);
        if (accesLocal.horsConnexion) {
          authentifie = false;
          viderSession();
        }
      }
    } finally {
      sessionVerifiee = true;
      verificationEnCours = false;
    }
  }

  async function ouvrirCopieLocale() {
    const copie = copieEnMemoire();
    if (!copie) return;
    await initialiser(copie);
    authentifie = true;
    erreurSession = null;
  }

  async function connecter(username: string, motDePasse: string) {
    await api.connecter(username, motDePasse);
    await initialiser();
    authentifie = true;
  }

  async function deconnecter() {
    if (accesLocal.horsConnexion) {
      verrouillerCopie();
      authentifie = false;
      viderSession();
      return;
    }
    try {
      await api.deconnecter();
      authentifie = false;
      viderSession();
      await supprimerCopie();
    } catch (erreur) {
      erreurSession = messageErreur(erreur);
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

  $effect(() => {
    if (accesLocal.horsConnexion && app.mode === 'simulation') changerMode('exploration');
  });

  $effect(() => {
    if (compact && app.mode === 'comparaison') situationOuverte = true;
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
<svelte:window
  ononline={() => {
    if (accesLocal.horsConnexion) void verifierSession();
  }}
  onoffline={() => void verifierSession()}
/>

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
{:else if accesLocal.horsConnexion && (!authentifie || !app.config || !app.reseau)}
  <main class="accueil">
    <section class="panneau accueil-local">
      <h1>Consultation hors connexion</h1>
      <CopieLocale mode="ouvrir" onOuverture={ouvrirCopieLocale} />
      <button onclick={verifierSession} disabled={verificationEnCours}>
        {verificationEnCours ? 'Vérification…' : 'Réessayer la connexion'}
      </button>
    </section>
  </main>
{:else if !authentifie}
  <Connexion onConnect={connecter} />
{:else if !app.config || !app.reseau}
  <main class="accueil">
    <p>{erreurSession ?? 'Chargement du réseau…'}</p>
    {#if erreurSession}
      <button onclick={verifierSession} disabled={verificationEnCours}>Réessayer</button>
    {/if}
  </main>
{:else}
  <div class="page" class:mode-visualisation={app.mode === 'visualisation'}>
    <div class="bloc-en-tete">
      <EnTete onDeconnexion={deconnecter} />
      {#if accesLocal.horsConnexion}
        <div class="etat-local panneau" role="status">
          <div>
            <strong>Hors connexion</strong>
            {#if accesLocal.plage}
              <span>
                Consultation en lecture seule. La copie couvre les années
                {accesLocal.plage.debut.slice(0, 4)} à {Number(accesLocal.plage.fin.slice(0, 4)) -
                  1}.
              </span>
            {:else}
              <span>Serveur inaccessible. Aucune copie ouverte.</span>
            {/if}
          </div>
          <button onclick={verifierSession} disabled={verificationEnCours}>Reconnecter</button>
        </div>
      {/if}
    </div>
    {#if app.mode === 'visualisation'}
      <TableauDeBord config={app.config} reseau={app.reseau} instantInitial={app.instant} />
    {:else}
      <FriseTemporelle />
      <div
        class="corps"
        style:grid-template-columns={compact
          ? undefined
          : `${largeurs.gauche}px auto minmax(0, 1fr) auto ${largeurs.droite}px`}
      >
        <div class="colonne-outils">
          <details
            class="panneau outils-principaux"
            open={!compact || outilsOuverts}
            ontoggle={(e) => {
              if (compact) outilsOuverts = e.currentTarget.open;
            }}
          >
            <summary>Couches</summary>
            <PanneauCouches />
          </details>
          <BarreOutils svg={svgPrincipal} />
        </div>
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
          <!-- Légende détachée du panneau de gauche : flotte sur la carte, repliable. -->
          <!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_click_events_have_key_events -->
          <details class="legende-flottante panneau" onclick={(e) => e.stopPropagation()}>
            <summary>Légende</summary>
            <Legende config={app.config} />
          </details>
          {#if app.etat?.simulation}
            <div class="bandeau-simulation">Situation simulée — rien n'est enregistré</div>
          {/if}
        </main>
        <Separateur cote="droite" />

        <details
          class="panneau situation"
          open={!compact || situationOuverte}
          ontoggle={(e) => {
            if (compact) situationOuverte = e.currentTarget.open;
          }}
        >
          <summary
            >{app.mode === 'comparaison'
              ? 'Régler et lire la comparaison'
              : 'Alertes et détails du réseau'}</summary
          >
          {#if app.mode === 'comparaison'}
            <PanneauComparaison />
          {:else}
            {#if app.mode === 'simulation'}
              <PanneauSimulation />
            {/if}
            {#if !accesLocal.horsConnexion}<PanneauRealimentation />{/if}
            <PanneauAlertes />
            <PanneauSystemeElectrique />
          {/if}
        </details>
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
    min-height: 100dvh;
    padding: 16px;
    color: var(--encre-secondaire);
  }
  .accueil-local {
    width: min(100%, 440px);
    padding: 20px;
  }
  .accueil-local > button {
    margin-top: 12px;
  }
  .bloc-en-tete {
    display: grid;
    min-width: 0;
    gap: 6px;
  }
  .etat-local {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px 12px;
    flex-wrap: wrap;
    background: var(--accent-clair);
  }
  .etat-local span {
    margin-inline-start: 5px;
  }
  .page {
    display: grid;
    grid-template-rows: auto auto minmax(0, 1fr);
    gap: 8px;
    height: 100dvh;
    padding: 8px 12px;
  }
  .page.mode-visualisation {
    grid-template-rows: auto minmax(0, 1fr);
  }
  .corps {
    display: grid;
    /* Colonnes (largeurs des panneaux) : style en ligne, réglé par les poignées. */
    gap: 0 4px;
    min-height: 0;
  }
  .colonne-outils {
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
    min-height: 0;
    overflow: auto;
  }
  .outils-principaux {
    overflow: visible;
  }
  details {
    min-width: 0;
    overflow: auto;
  }
  summary {
    display: none;
  }
  .centre {
    position: relative;
    min-height: 0;
    overflow: hidden;
    background: var(--fond-carte);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
  }
  .cote-a-cote {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    height: 100%;
  }
  figure {
    position: relative;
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
  .legende-flottante {
    position: absolute;
    bottom: 8px;
    left: 8px;
    z-index: 5;
    max-width: 260px;
    max-height: calc(100% - 16px);
    overflow: auto;
    padding: 6px 10px;
    box-shadow: 0 2px 10px rgb(0 0 0 / 0.18);
  }
  .legende-flottante :global(h2) {
    display: none;
  }
  .legende-flottante > summary {
    display: list-item;
    cursor: pointer;
    font-weight: 650;
    color: var(--titre-panneau);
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
    width: max-content;
    max-width: 94%;
    text-align: center;
  }
  @media (max-width: 1050px) {
    .page,
    .page.mode-visualisation {
      height: auto;
      min-height: 100dvh;
      grid-template-rows: auto;
      align-content: start;
    }
    .corps {
      grid-template-areas: 'carte' 'situation' 'outils';
      grid-template-columns: minmax(0, 1fr);
      gap: 8px;
    }
    .corps > :global(.separateur) {
      display: none;
    }
    .colonne-outils {
      grid-area: outils;
      overflow: visible;
    }
    .situation {
      grid-area: situation;
    }
    .centre {
      grid-area: carte;
    }
    .centre {
      min-height: 0;
    }
    .centre > :global(svg.schema) {
      height: clamp(23rem, 58dvh, 37rem);
    }
    .cote-a-cote {
      height: auto;
    }
    figure {
      height: clamp(20rem, 52dvh, 33rem);
    }
    details {
      overflow: visible;
    }
    summary {
      display: list-item;
      min-height: 34px;
      padding: 6px 0;
      cursor: pointer;
      font-weight: 650;
      color: var(--titre-panneau);
    }
  }
  @media (max-width: 600px) {
    .page {
      padding: 6px 8px;
    }
    .cote-a-cote {
      grid-template-columns: minmax(0, 1fr);
    }
    figure {
      border-right: 0;
      border-bottom: 1px solid var(--bordure);
    }
  }
</style>
