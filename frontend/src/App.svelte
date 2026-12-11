<!--
  Page principale : en-tête, frise temporelle (onglet Exploration seulement : ailleurs, la carte
  prend toute la hauteur et l'instant se choisit dans le panneau de droite), puis trois colonnes
  (couches et outils, schéma, panneau du mode courant). La logique et les appels à l'API sont
  dans lib/etat.svelte.ts.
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
  import { precharger3d } from './lib/prechargement3d';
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
  /** Vue 3D plein écran (onglet Exploration), chargée à la demande avec three.js. */
  let vue3dOuverte = $state(false);
  /** Simulation sauvegardée à montrer en 3D (null : situation réelle à l'instant de la frise). */
  let scenario3d = $state<number | null>(null);

  function precharger() {
    void precharger3d(app.instant, scenario3d).catch(() => undefined);
  }
  let outilsOuverts = $state(false);
  let situationOuverte = $state(false);
  /** Carte en plein cadre : panneaux latéraux masqués (la frise reste visible). */
  let carteAgrandie = $state(false);
  let legendeOuverte = $state(false);

  onMount(() => {
    chargerPreferences();
    chargerDisposition();
    initialiserAccesLocal();
    void verifierSession();
    const format = window.matchMedia('(max-width: 1050px)');
    const ajuster = () => (compact = format.matches);
    ajuster();
    format.addEventListener('change', ajuster);
    // La légende s'ouvre d'emblée seulement si l'écran est assez haut pour ne pas gêner.
    legendeOuverte = window.matchMedia('(min-height: 860px)').matches;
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
    <img class="logo-accueil" src="/edf-logo.svg" alt="EDF" />
    {#if erreurSession}
      <p>{erreurSession}</p>
      <button
        class="primaire"
        onclick={() => {
          sessionVerifiee = false;
          void verifierSession();
        }}>Réessayer</button
      >
    {:else}
      <p><span class="rotation" aria-hidden="true"></span> Vérification de la session…</p>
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
    <img class="logo-accueil" src="/edf-logo.svg" alt="EDF" />
    {#if erreurSession}
      <p>{erreurSession}</p>
      <button class="primaire" onclick={verifierSession} disabled={verificationEnCours}
        >Réessayer</button
      >
    {:else}
      <p><span class="rotation" aria-hidden="true"></span> Chargement du réseau…</p>
    {/if}
  </main>
{:else}
  <div class="page" class:mode-visualisation={app.mode === 'visualisation'}>
    <div class="bloc-en-tete">
      <EnTete onDeconnexion={deconnecter} />
      {#if accesLocal.horsConnexion}
        <div class="etat-local" role="status">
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
          <button class="primaire" onclick={verifierSession} disabled={verificationEnCours}
            >Reconnecter</button
          >
        </div>
      {/if}
    </div>
    {#if app.mode === 'visualisation'}
      <TableauDeBord config={app.config} reseau={app.reseau} instantInitial={app.instant} />
    {:else}
      <div class="espace-travail" class:avec-frise={app.mode === 'exploration'}>
        {#if app.mode === 'exploration'}
          <FriseTemporelle />
        {/if}
        <div
          class="corps"
          class:agrandie={carteAgrandie && !compact}
          style:grid-template-columns={compact || carteAgrandie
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
            {#if app.mode === 'exploration'}
              <div class="bloc-3d">
                {#if app.scenarios.length}
                  <label>
                    <span>Situation affichée en 3D</span>
                    <select bind:value={scenario3d}>
                      <option value={null}>Situation réelle (instant de la frise)</option>
                      {#each app.scenarios as s (s.id)}
                        <option value={s.id}>Simulation « {s.nom} »</option>
                      {/each}
                    </select>
                  </label>
                {/if}
                <!-- Préchargement dès l'approche : au clic, la vue est en général déjà prête. -->
                <button
                  class="bouton-3d"
                  onpointerenter={precharger}
                  onfocus={precharger}
                  onclick={() => (vue3dOuverte = true)}
                  title="Afficher la Corse en relief, en plein écran"
                >
                  <span aria-hidden="true">⛰</span> Vue 3D de la Corse
                </button>
              </div>
            {/if}
          </div>
          <Separateur cote="gauche" />

          <!-- Un clic dans le vide referme la fenêtre de détail (Échap au clavier). -->
          <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
          <main
            class="centre"
            class:simulee={app.etat?.simulation}
            onclick={() => (app.selection = null)}
          >
            {#if coteACote}
              <div class="cote-a-cote">
                <figure>
                  <figcaption>
                    <span class="repere-figure">A</span>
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
                    <span class="repere-figure b">B</span>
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
                agrandie={carteAgrandie}
                onagrandir={compact ? undefined : () => (carteAgrandie = !carteAgrandie)}
                focus={app.focusCarte}
                bind:svg={svgPrincipal}
              />
            {/if}
            {#if enSimulation}
              <OutilsCarte />
            {/if}
            <!-- Légende détachée du panneau de gauche : flotte sur la carte, repliable. -->
            <!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_click_events_have_key_events -->
            <details
              class="legende-flottante"
              open={!compact && legendeOuverte}
              onclick={(e) => e.stopPropagation()}
            >
              <summary>
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M4 6h2M4 12h2M4 18h2M10 6h10M10 12h10M10 18h10" />
                </svg>
                Légende
              </summary>
              <Legende config={app.config} />
            </details>
            {#if app.etat?.simulation}
              <div class="bandeau-simulation">
                <span class="point-direct" aria-hidden="true"></span>
                Situation simulée — rien n'est enregistré
              </div>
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
      </div>
      <PopupDetails />
      {#if vue3dOuverte}
        {#await import('./components/Carte3D.svelte') then module}
          <module.default
            instant={app.instant}
            scenario={scenario3d}
            onfermer={() => (vue3dOuverte = false)}
          />
        {/await}
      {/if}
      <FormulairePoste />
      <FormulaireLigne />
      <SchemaPoste />
    {/if}
  </div>
{/if}

<style>
  /* Écrans d'attente (vérification de la session, chargement du réseau). */
  .accueil {
    display: grid;
    place-content: center;
    justify-items: center;
    gap: 14px;
    min-height: 100dvh;
    padding: 16px;
    color: var(--encre-secondaire);
    background:
      radial-gradient(circle at 20% 10%, rgb(16 87 200 / 0.1), transparent 45%),
      radial-gradient(circle at 85% 90%, rgb(255 94 17 / 0.1), transparent 40%), var(--fond-page);
  }
  .accueil p {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 0;
  }
  .logo-accueil {
    width: 120px;
    height: auto;
  }
  .accueil-local {
    width: min(100%, 440px);
    padding: 20px;
  }
  .accueil-local > button {
    margin-top: 12px;
  }

  /* Page : en-tête pleine largeur, puis espace de travail (frise et trois colonnes). */
  .page {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    height: 100dvh;
  }
  .bloc-en-tete {
    display: grid;
    min-width: 0;
    z-index: 10;
  }
  .etat-local {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px 12px;
    flex-wrap: wrap;
    padding: 8px 18px;
    background: var(--edf-orange-pale);
    border-bottom: 1px solid var(--bordure);
  }
  .etat-local span {
    margin-inline-start: 5px;
  }
  .espace-travail {
    display: grid;
    grid-template-rows: minmax(0, 1fr);
    gap: 8px;
    min-height: 0;
    padding: 8px 10px 10px;
  }
  .espace-travail.avec-frise {
    grid-template-rows: auto minmax(0, 1fr);
  }
  .corps {
    display: grid;
    /* Colonnes (largeurs des panneaux) : style en ligne, réglé par les poignées. */
    gap: 0 4px;
    min-height: 0;
  }
  .corps.agrandie {
    grid-template-columns: minmax(0, 1fr);
  }
  .corps.agrandie > :global(:not(.centre)) {
    display: none;
  }
  .colonne-outils {
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
    min-height: 0;
    overflow: auto;
    padding-bottom: 2px;
  }
  .outils-principaux {
    overflow: visible;
  }
  /* Bouton de la vue 3D (et choix de la situation) : calé en bas de la colonne d'outils. */
  .bloc-3d {
    margin-top: auto;
    display: grid;
    gap: 6px;
  }
  .bloc-3d label {
    display: grid;
    gap: 3px;
    font-size: 12px;
    color: var(--encre-secondaire);
  }
  .bouton-3d {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    min-height: 44px;
    padding: 10px 14px;
    border: 1px solid transparent;
    border-radius: var(--rayon-moyen);
    background: linear-gradient(135deg, #001a70 0%, #1057c8 60%, #3ab0ff 100%);
    color: #fff;
    font-weight: 700;
    letter-spacing: 0.02em;
    box-shadow: 0 6px 18px -6px rgb(16 87 200 / 0.7);
    cursor: pointer;
    transition:
      transform var(--transition),
      box-shadow var(--transition);
  }
  .bouton-3d:hover,
  .bouton-3d:focus-visible {
    transform: translateY(-1px);
    box-shadow: 0 10px 26px -8px rgb(58 176 255 / 0.9);
  }
  .bouton-3d span {
    font-size: 18px;
  }
  details {
    min-width: 0;
    overflow: auto;
  }
  summary {
    display: none;
  }

  /* Carte. */
  .centre {
    position: relative;
    min-height: 0;
    overflow: hidden;
    background: var(--fond-carte);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre-douce);
    transition: box-shadow var(--transition);
  }
  .centre.simulee {
    box-shadow:
      inset 0 0 0 2px var(--comparaison),
      var(--ombre-douce);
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
  figure:last-child {
    border-right: 0;
  }
  figcaption {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 12px;
    font-weight: 650;
    color: var(--titre-panneau);
    background: var(--surface);
    border-bottom: 1px solid var(--bordure);
  }
  .repere-figure {
    display: inline-grid;
    place-items: center;
    width: 22px;
    height: 22px;
    border-radius: 6px;
    background: var(--accent);
    color: #ffffff;
    font-size: 12px;
    font-weight: 800;
  }
  .repere-figure.b {
    background: var(--comparaison);
  }

  /* Légende flottante (en bas à gauche de la carte). */
  .legende-flottante {
    position: absolute;
    bottom: 12px;
    left: 12px;
    z-index: 5;
    max-width: 270px;
    max-height: calc(100% - 24px);
    overflow: auto;
    padding: 8px 12px;
    background: color-mix(in srgb, var(--surface) 93%, transparent);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre-flottante);
    backdrop-filter: blur(8px);
  }
  .legende-flottante :global(h2) {
    display: none;
  }
  .legende-flottante > summary {
    display: flex;
    align-items: center;
    gap: 7px;
    cursor: pointer;
    font-weight: 700;
    font-size: 13px;
    color: var(--titre-panneau);
    list-style: none;
    user-select: none;
  }
  .legende-flottante > summary::-webkit-details-marker {
    display: none;
  }
  .legende-flottante > summary::after {
    content: '';
    width: 7px;
    height: 7px;
    margin-left: auto;
    border-right: 2px solid currentColor;
    border-bottom: 2px solid currentColor;
    transform: rotate(-135deg) translate(-2px, -2px);
    transition: transform var(--transition);
    opacity: 0.6;
  }
  .legende-flottante[open] > summary {
    margin-bottom: 8px;
  }
  .legende-flottante[open] > summary::after {
    transform: rotate(45deg);
  }
  .legende-flottante summary svg {
    width: 16px;
    height: 16px;
    fill: none;
    stroke: var(--edf-orange);
    stroke-width: 2.2;
    stroke-linecap: round;
  }

  .bandeau-simulation {
    position: absolute;
    bottom: 14px;
    left: 50%;
    z-index: 4;
    display: flex;
    align-items: center;
    gap: 8px;
    transform: translateX(-50%);
    background: var(--comparaison);
    color: #fff;
    padding: 6px 14px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    box-shadow: 0 6px 18px -6px rgb(106 76 226 / 0.6);
    pointer-events: none;
    width: max-content;
    max-width: 60%;
    text-align: center;
  }
  .point-direct {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #ffffff;
    animation: clignote 1.4s ease-in-out infinite;
  }
  @keyframes clignote {
    50% {
      opacity: 0.25;
    }
  }

  /* Panneau de droite : sections séparées par un filet. */
  .situation {
    padding: 14px 16px;
  }
  .situation :global(section + section),
  .situation > :global(section ~ section) {
    margin-top: 6px;
    padding-top: 2px;
    border-top: 1px solid var(--bordure);
  }

  @media (max-width: 1050px) {
    .page,
    .page.mode-visualisation {
      height: auto;
      min-height: 100dvh;
      grid-template-rows: auto;
      align-content: start;
    }
    .espace-travail {
      padding: 8px;
      gap: 8px;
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
      min-height: 0;
    }
    .centre > :global(.carte-schema) {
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
    .cote-a-cote {
      grid-template-columns: minmax(0, 1fr);
    }
    figure {
      border-right: 0;
      border-bottom: 1px solid var(--bordure);
    }
    .bandeau-simulation {
      max-width: 90%;
      bottom: 64px;
    }
  }
</style>
