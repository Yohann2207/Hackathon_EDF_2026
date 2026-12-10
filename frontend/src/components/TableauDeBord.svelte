<script lang="ts">
  import { api, messageErreur } from '../lib/api';
  import type {
    CategorieEvenement,
    ConfigPublique,
    DonneesVisualisation,
    EtatReseau,
    Reseau,
  } from '../lib/types';
  import {
    CATEGORIES_EVENEMENTS,
    courbePuissance,
    dateCourte,
    dateHeure,
    evenementActif,
    HEURE_MS,
    horairesCourbes,
    indisponibilitesParLigne,
    isoCivil,
    JOUR_MS,
    mesuresSimulees,
    moyenneMesures,
    nombreDecimal,
    nombreEntier,
    puissancesParSemaine,
    semaineIso,
    tempsCivil,
  } from '../lib/visualisation';
  import CourbeChronologique from './CourbeChronologique.svelte';
  import GraphiqueEvenements from './GraphiqueEvenements.svelte';
  import JaugeSante from './JaugeSante.svelte';
  import Schema from './Schema.svelte';

  /** Couches de la mini-carte : l'essentiel, sans les noms ni les transits. */
  const COUCHES_CARTE = {
    fond: true,
    lignes: true,
    postes: true,
    risques: true,
    noms: false,
    transformateurs: false,
    transits: false,
  };
  const MAX_POSTES_CLASSES = 8;

  interface Periode {
    debut: string;
    fin: string;
  }

  interface Props {
    config: ConfigPublique;
    reseau: Reseau;
    instantInitial: string;
  }

  let { config, reseau, instantInitial }: Props = $props();
  let periodeChoisie = $state<Periode | null>(null);
  let instantChoisi = $state<number | null>(null);
  let posteChoisi = $state('');
  let ligneChoisie = $state('');
  let categorieChoisie = $state<CategorieEvenement | ''>('');
  let triMesures = $state<'nom' | 'courant' | 'tension'>('nom');
  let donnees = $state<DonneesVisualisation | null>(null);
  let situation = $state<EtatReseau | null>(null);
  let chargement = $state(false);
  let erreurDonnees = $state('');
  let erreurSituation = $state('');

  const origine = $derived(tempsCivil(instantInitial || config.maintenant));
  const dates = $derived(periodeChoisie ?? periodeRecente(origine, 30));
  const intervalle = $derived.by(() => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dates.debut) || !/^\d{4}-\d{2}-\d{2}$/.test(dates.fin)) {
      return null;
    }
    const debut = tempsCivil(dates.debut);
    const fin = tempsCivil(dates.fin) + JOUR_MS;
    return debut < fin && fin - debut <= 1830 * JOUR_MS && dates.fin < '9999-12-31'
      ? { debut, fin }
      : null;
  });
  const instant = $derived(
    intervalle
      ? Math.min(
          intervalle.fin - HEURE_MS,
          Math.max(intervalle.debut, instantChoisi ?? Math.floor(origine / HEURE_MS) * HEURE_MS),
        )
      : null,
  );
  const instantIso = $derived(instant !== null ? isoCivil(instant) : null);
  const semaine = $derived(instant !== null ? semaineIso(instant) : null);
  const etatAuCurseur = $derived(situation?.instant.slice(0, 16) === instantIso ? situation : null);
  const horsCouverture = $derived(etatAuCurseur?.temporalite === null);
  const referenceEdf = $derived(config.couverture_reference !== null);
  const etatsLignes = $derived(
    new Map((etatAuCurseur?.lignes ?? []).map((ligne) => [ligne.ligne_id, ligne])),
  );
  const comparerNom = new Intl.Collator('fr', { numeric: true });
  const postes = $derived([...reseau.postes].sort((a, b) => comparerNom.compare(a.nom, b.nom)));
  const lignes = $derived([...reseau.lignes].sort((a, b) => comparerNom.compare(a.nom, b.nom)));
  const lignesObservees = $derived(
    lignes.filter((ligne) => !ligneChoisie || ligne.id === ligneChoisie),
  );
  const nomsPostes = $derived(new Map(postes.map((poste) => [poste.id, poste.nom])));
  const nomsLignes = $derived(new Map(lignes.map((ligne) => [ligne.id, ligne.nom])));
  const categories = Object.entries(CATEGORIES_EVENEMENTS) as [
    CategorieEvenement,
    { libelle: string; couleur: string },
  ][];
  const raccourcis = $derived([
    ...(config.couverture_reference?.historique ?? []).map((plage) => ({
      ...plage,
      libelle: `Historique ${plage.debut.slice(0, 4)}`,
    })),
    ...(config.couverture_reference?.previsionnel ?? []).map((plage) => ({
      ...plage,
      libelle: `Prévisions ${plage.debut.slice(0, 4)}`,
    })),
  ]);
  const consommations = $derived(
    (donnees?.consommations ?? [])
      .filter(
        (mesure) => mesure.semaine === semaine && (!posteChoisi || mesure.poste_id === posteChoisi),
      )
      .sort((a, b) => b.valeur_mw - a.valeur_mw || comparerNom.compare(a.poste_id, b.poste_id)),
  );
  const puissancesHebdomadaires = $derived(
    puissancesParSemaine(donnees?.consommations ?? [], posteChoisi),
  );
  const puissance = $derived(
    semaine !== null ? (puissancesHebdomadaires.get(semaine) ?? null) : null,
  );
  const puissanceTemps = $derived(
    intervalle ? courbePuissance(intervalle, puissancesHebdomadaires) : [],
  );
  const referenceBarres = $derived(Math.max(1, ...consommations.map((mesure) => mesure.valeur_mw)));
  const evenementsLignes = $derived(
    (donnees?.evenements ?? []).filter(
      (evenement) => !ligneChoisie || evenement.ligne_id === ligneChoisie,
    ),
  );
  const evenementsVisibles = $derived(
    categorieChoisie
      ? evenementsLignes.filter((evenement) => evenement.categorie === categorieChoisie)
      : evenementsLignes,
  );
  const consignations = $derived(
    donnees
      ? evenementsLignes.filter((evenement) => evenement.categorie === 'consignation').length
      : null,
  );
  const etatsAuCurseur = $derived(
    (etatAuCurseur?.lignes ?? []).filter(
      (ligne) => !ligneChoisie || ligne.ligne_id === ligneChoisie,
    ),
  );
  const indisponibilites = $derived(
    etatAuCurseur?.temporalite ? etatsAuCurseur.filter((ligne) => !ligne.en_service).length : null,
  );
  const etatsSpeciaux = $derived(etatsAuCurseur.filter((ligne) => ligne.etat === 'special').length);
  const incidents = $derived(
    etatAuCurseur?.temporalite === 'historique' &&
      config.etats.special &&
      (!referenceEdf || etatsSpeciaux)
      ? etatsSpeciaux
      : null,
  );
  const plagesParLigne = $derived(indisponibilitesParLigne(donnees?.plages_hors_service ?? []));
  const mesuresTemps = $derived.by(() => {
    if (!intervalle || !donnees) return { courant: [], tension: [] };
    const ids = new Set(lignesObservees.map((ligne) => ligne.id));
    const horaires = horairesCourbes(intervalle, donnees.plages_hors_service, ids);
    const valeurs = horaires.map((t) =>
      moyenneMesures(
        lignesObservees.map((ligne) => mesuresSimulees(ligne, t, ligneEnService(ligne.id, t))),
      ),
    );
    return {
      courant: horaires.map((t, i) => ({ instant: t, valeur: valeurs[i].courant_a })),
      tension: horaires.map((t, i) => ({ instant: t, valeur: valeurs[i].tension_kv })),
    };
  });
  const mesures = $derived.by(() => {
    const instantCourant = instant;
    if (instantCourant === null) return [];
    const valeurs = lignesObservees.map((ligne) => {
      const etat = etatsLignes.get(ligne.id);
      return {
        ligne,
        etat: etat ? (config.etats[etat.etat]?.libelle ?? etat.etat) : null,
        ...mesuresSimulees(
          ligne,
          instantCourant,
          etat?.en_service ?? ligneEnService(ligne.id, instantCourant),
        ),
      };
    });
    if (triMesures === 'courant') valeurs.sort((a, b) => b.courant_a - a.courant_a);
    if (triMesures === 'tension')
      valeurs.sort((a, b) => (b.tension_kv ?? -1) - (a.tension_kv ?? -1));
    return valeurs;
  });
  const moyennesAuCurseur = $derived(moyenneMesures(mesures));
  const libelleLignes = $derived(
    ligneChoisie ? (nomsLignes.get(ligneChoisie) ?? ligneChoisie) : 'Moyenne des lignes affichées',
  );

  /** Postes hors tension à l'instant du curseur (contraintes topologiques). */
  const postesHorsTension = $derived(
    etatAuCurseur?.temporalite
      ? [
          ...new Set(
            etatAuCurseur.contraintes
              .filter((c) => c.id.startsWith('TOPO-HT-'))
              .flatMap((c) => c.postes),
          ),
        ]
      : [],
  );
  const risquesN1 = $derived(etatAuCurseur?.temporalite ? etatAuCurseur.risques_n1 : []);
  const analyseN1 = $derived(etatAuCurseur?.analyse_n1_disponible ?? false);
  const topPostes = $derived(consommations.slice(0, MAX_POSTES_CLASSES));
  const selectionCarte = $derived(
    posteChoisi
      ? { type: 'poste' as const, id: posteChoisi }
      : ligneChoisie
        ? { type: 'ligne' as const, id: ligneChoisie }
        : null,
  );

  /** Un clic sur la mini-carte filtre le tableau de bord sur ce poste ou cette ligne. */
  function surCarte(cible: { type: 'ligne' | 'poste'; id: string }) {
    if (cible.type === 'poste') posteChoisi = posteChoisi === cible.id ? '' : cible.id;
    else ligneChoisie = ligneChoisie === cible.id ? '' : cible.id;
  }

  /** Un clic sur une alerte filtre sur son poste ou sa ligne. */
  function filtrerSur(type: 'poste' | 'ligne', id: string) {
    if (type === 'poste') posteChoisi = id;
    else ligneChoisie = id;
  }

  $effect(() => {
    const periode = intervalle;
    donnees = null;
    erreurDonnees = '';
    chargement = periode !== null;
    if (!periode) return;
    const controleur = new AbortController();
    const minuterie = setTimeout(async () => {
      try {
        const resultat = await api.visualisation(
          isoCivil(periode.debut),
          isoCivil(periode.fin),
          controleur.signal,
        );
        if (!controleur.signal.aborted) donnees = resultat;
      } catch (erreur) {
        if (!controleur.signal.aborted) erreurDonnees = messageErreur(erreur);
      } finally {
        if (!controleur.signal.aborted) chargement = false;
      }
    }, 140);
    return () => {
      clearTimeout(minuterie);
      controleur.abort();
    };
  });

  $effect(() => {
    const date = instantIso;
    erreurSituation = '';
    if (!date) return;
    const controleur = new AbortController();
    const minuterie = setTimeout(async () => {
      try {
        const resultat = await api.etat(date, controleur.signal);
        if (!controleur.signal.aborted) situation = resultat;
      } catch (erreur) {
        if (!controleur.signal.aborted) erreurSituation = messageErreur(erreur);
      }
    }, 140);
    return () => {
      clearTimeout(minuterie);
      controleur.abort();
    };
  });

  function jourCivil(instant: number): string {
    return isoCivil(instant).slice(0, 10);
  }

  function periodeRecente(reference: number, jours: number): Periode {
    return { debut: jourCivil(reference - (jours - 1) * JOUR_MS), fin: jourCivil(reference) };
  }

  function choisirInstant(valeur: number) {
    if (Number.isFinite(valeur)) instantChoisi = Math.floor(valeur / HEURE_MS) * HEURE_MS;
  }

  function ligneEnService(ligneId: string, instant: number): boolean {
    return !plagesParLigne
      .get(ligneId)
      ?.some(({ debut, fin }) => debut <= instant && instant < fin);
  }

  function choisirPlage(plage: { debut: string; fin: string }) {
    periodeChoisie = { debut: plage.debut.slice(0, 10), fin: jourCivil(tempsCivil(plage.fin) - 1) };
    choisirInstant(tempsCivil(plage.debut));
  }
</script>

<main class="dashboard" aria-labelledby="titre-visualisation">
  <div class="contenu">
    <div class="entete-dashboard">
      <h2 id="titre-visualisation">Tableau de bord du réseau</h2>
      {#if instant !== null}
        <p>
          Instant observé <time datetime={instantIso ?? undefined}>{dateHeure.format(instant)}</time
          >
        </p>
      {/if}
    </div>

    <section class="carte filtres" aria-label="Filtres du tableau de bord">
      <div class="champs">
        <label>
          <span>Du</span>
          <input
            type="date"
            value={dates.debut}
            oninput={(e) => (periodeChoisie = { ...dates, debut: e.currentTarget.value })}
          />
        </label>
        <label>
          <span>Au</span>
          <input
            type="date"
            value={dates.fin}
            oninput={(e) => (periodeChoisie = { ...dates, fin: e.currentTarget.value })}
          />
        </label>
        <label class="equipement">
          <span id="tableau-filtre-poste">Poste</span>
          <select aria-labelledby="tableau-filtre-poste" bind:value={posteChoisi}>
            <option value="">Tous les postes</option>
            {#each postes as poste (poste.id)}
              <option value={poste.id}>{poste.nom}</option>
            {/each}
          </select>
        </label>
        <label class="equipement">
          <span id="tableau-filtre-ligne">Ligne</span>
          <select aria-labelledby="tableau-filtre-ligne" bind:value={ligneChoisie}>
            <option value="">Toutes les lignes</option>
            {#each lignes as ligne (ligne.id)}
              <option value={ligne.id}>{ligne.nom}</option>
            {/each}
          </select>
        </label>
        <label class="equipement">
          <span id="tableau-filtre-evenement">Type d’événement</span>
          <select aria-labelledby="tableau-filtre-evenement" bind:value={categorieChoisie}>
            <option value="">Tous les types</option>
            {#each categories as [categorie, { libelle }] (categorie)}
              <option value={categorie}>{libelle}</option>
            {/each}
          </select>
        </label>
        {#if posteChoisi || ligneChoisie || categorieChoisie}
          <button
            class="effacer"
            onclick={() => {
              posteChoisi = '';
              ligneChoisie = '';
              categorieChoisie = '';
            }}>Effacer les filtres</button
          >
        {/if}
      </div>

      <div class="raccourcis" aria-label="Raccourcis de période">
        <button onclick={() => (periodeChoisie = periodeRecente(instant ?? origine, 7))}
          >7 jours</button
        >
        <button onclick={() => (periodeChoisie = periodeRecente(instant ?? origine, 30))}
          >30 jours</button
        >
        {#each raccourcis as plage (plage.debut)}
          <button onclick={() => choisirPlage(plage)}>{plage.libelle}</button>
        {/each}
      </div>

      {#if intervalle && instant !== null}
        {@const debut = intervalle.debut}
        <div class="chronologie">
          <div class="entete-chronologie">
            <label for="tableau-chronologie">Chronologie</label>
            <label class="heure-curseur">
              <span>Date et heure du curseur</span>
              <input
                type="datetime-local"
                min={isoCivil(debut)}
                max={isoCivil(intervalle.fin - HEURE_MS)}
                step="3600"
                value={instantIso}
                onchange={(e) => choisirInstant(tempsCivil(e.currentTarget.value))}
              />
            </label>
          </div>
          <div class="frise">
            <input
              id="tableau-chronologie"
              type="range"
              min="0"
              max={(intervalle.fin - debut) / HEURE_MS - 1}
              step="1"
              value={(instant - debut) / HEURE_MS}
              aria-valuetext={dateHeure.format(instant)}
              oninput={(e) => choisirInstant(debut + e.currentTarget.valueAsNumber * HEURE_MS)}
            />
            <span class="bornes discret">
              <span>{dateCourte.format(debut)}</span>
              <span>{dateCourte.format(intervalle.fin - JOUR_MS)}</span>
            </span>
          </div>
        </div>
      {:else}
        <p class="erreur" role="alert">Choisissez une période valide, de 1 à 1 830 jours.</p>
      {/if}
    </section>

    {#if erreurDonnees}
      <p class="erreur" role="alert">{erreurDonnees}</p>
    {/if}
    {#if erreurSituation}
      <p class="erreur" role="alert">{erreurSituation}</p>
    {/if}
    {#if chargement}
      <p class="discret chargement" role="status">Chargement des données de la période…</p>
    {/if}

    <div class="carte">
      <JaugeSante etat={etatAuCurseur} parametres={config.sante_reseau} />
    </div>

    <section class="indicateurs" aria-label="Indicateurs">
      <article class="carte indicateur puissance">
        <h3>Puissance consommée</h3>
        <p class="chiffre">
          {puissance === null ? '—' : nombreDecimal.format(puissance)} <small>MW</small>
        </p>
        <p class="discret">
          {semaine === null
            ? 'Référence hebdomadaire'
            : `Semaine ${semaine} · ${consommations.length} poste(s)`}
        </p>
      </article>
      <article class="carte indicateur tension" class:alerte={postesHorsTension.length > 0}>
        <h3>Postes hors tension</h3>
        <p class="chiffre">{etatAuCurseur?.temporalite ? postesHorsTension.length : '—'}</p>
        <p class="discret">
          {horsCouverture
            ? 'Date hors couverture'
            : analyseN1
              ? 'Au curseur'
              : 'Sources non renseignées'}
        </p>
      </article>
      <article class="carte indicateur risque" class:alerte={risquesN1.length > 0}>
        <h3>Risques N-1</h3>
        <p class="chiffre">{analyseN1 && etatAuCurseur?.temporalite ? risquesN1.length : '—'}</p>
        <p class="discret">Lignes dont la perte couperait un poste</p>
      </article>
      <article class="carte indicateur indisponible">
        <h3>Lignes indisponibles</h3>
        <p class="chiffre">{indisponibilites ?? '—'}</p>
        <p class="discret">
          {horsCouverture ? 'Date hors couverture' : 'À la date et à l’heure du curseur'}
        </p>
      </article>
      <article class="carte indicateur consigne">
        <h3>Consignations</h3>
        <p class="chiffre">{consignations ?? '—'}</p>
        <p class="discret">
          {referenceEdf ? 'Travaux prévus sur la période' : 'Événements sur la période'}
        </p>
      </article>
      {#if incidents !== null}
        <article class="carte indicateur incident">
          <h3>Incidents en cours</h3>
          <p class="chiffre">{incidents}</p>
          <p class="discret">États spéciaux historiques</p>
        </article>
      {/if}
    </section>

    <div class="rangee principale">
      <section class="carte" aria-labelledby="titre-courbe-puissance">
        <div class="entete-carte">
          <div>
            <h3 id="titre-courbe-puissance">Évolution sur la période</h3>
            <p class="discret">Cliquez dans un graphique pour déplacer le curseur.</p>
          </div>
        </div>
        {#if intervalle && instant !== null && donnees}
          <CourbeChronologique
            titre="Puissance consommée"
            description={posteChoisi
              ? (nomsPostes.get(posteChoisi) ?? posteChoisi)
              : 'Somme des postes renseignés · profil hebdomadaire'}
            unite="MW"
            couleur="#1057c8"
            points={puissanceTemps}
            valeur={puissance}
            {intervalle}
            {instant}
            {choisirInstant}
          />
          <GraphiqueEvenements
            debut={intervalle.debut}
            fin={intervalle.fin}
            {instant}
            evenements={evenementsVisibles}
            {choisirInstant}
          />
        {:else}
          <p class="discret">Chargement…</p>
        {/if}
      </section>

      <section class="carte carte-reseau" aria-labelledby="titre-carte">
        <div class="entete-carte">
          <div>
            <h3 id="titre-carte">Réseau au curseur</h3>
            <p class="discret">Cliquez un poste ou une ligne pour filtrer.</p>
          </div>
        </div>
        <div class="mini-carte">
          {#if etatAuCurseur}
            <Schema
              {reseau}
              {config}
              etat={etatAuCurseur}
              couches={COUCHES_CARTE}
              selection={selectionCarte}
              onselection={surCarte}
              titre="Mini-carte du réseau à l’instant du curseur"
            />
          {:else}
            <p class="discret">Chargement…</p>
          {/if}
        </div>
      </section>
    </div>

    <div class="rangee">
      <section class="carte" aria-labelledby="titre-consommation">
        <div class="entete-carte">
          <div>
            <h3 id="titre-consommation">Postes les plus consommateurs</h3>
            <p class="discret">
              {referenceEdf
                ? 'Référence hebdomadaire du classeur EDF.'
                : 'Référence hebdomadaire de la base.'}
            </p>
          </div>
        </div>
        {#if topPostes.length}
          <ul class="liste-puissance">
            {#each topPostes as mesure (mesure.poste_id)}
              <li>
                <button class="lien" onclick={() => filtrerSur('poste', mesure.poste_id)}>
                  {nomsPostes.get(mesure.poste_id) ?? mesure.poste_id}
                </button>
                <span class="barre-puissance" aria-hidden="true">
                  <span style:width="{Math.max(0, mesure.valeur_mw / referenceBarres) * 100}%"
                  ></span>
                </span>
                <strong>{nombreDecimal.format(mesure.valeur_mw)} <small>MW</small></strong>
              </li>
            {/each}
          </ul>
        {:else if donnees}
          <p class="discret">Aucune valeur renseignée pour cette semaine et ce filtre.</p>
        {/if}
      </section>

      <section class="carte" aria-labelledby="titre-surveiller">
        <div class="entete-carte">
          <div>
            <h3 id="titre-surveiller">À surveiller</h3>
            <p class="discret">Situation du réseau à l’instant du curseur.</p>
          </div>
        </div>
        {#if !etatAuCurseur?.temporalite}
          <p class="discret">Aucune situation connue à cet instant.</p>
        {:else}
          <ul class="alertes">
            {#each postesHorsTension as posteId (posteId)}
              <li class="critique">
                <button class="lien" onclick={() => filtrerSur('poste', posteId)}>
                  {nomsPostes.get(posteId) ?? posteId}
                </button>
                <span>hors tension</span>
              </li>
            {/each}
            {#each risquesN1 as risque (risque.ligne_id)}
              <li>
                <button class="lien" onclick={() => filtrerSur('ligne', risque.ligne_id)}>
                  {nomsLignes.get(risque.ligne_id) ?? risque.ligne_id}
                </button>
                <span>
                  couperait {risque.postes_coupes.map((id) => nomsPostes.get(id) ?? id).join(', ')}
                </span>
              </li>
            {/each}
          </ul>
          {#if !postesHorsTension.length && !risquesN1.length}
            <p class="discret">
              {analyseN1
                ? 'Rien à signaler : aucun poste hors tension, aucun risque N-1.'
                : 'Analyse N-1 indisponible : sources d’alimentation non renseignées.'}
            </p>
          {/if}
        {/if}
      </section>
    </div>

    <section class="carte evenements" aria-labelledby="titre-evenements">
      <div class="entete-carte">
        <div>
          <h3 id="titre-evenements">Travaux et événements</h3>
          <p class="discret">
            Cliquez sur une date pour déplacer le curseur. Les événements actifs sont surlignés.
          </p>
        </div>
      </div>
      {#if intervalle && instant !== null && donnees}
        {#if evenementsVisibles.length}
          <div class="defilement-table grille-evenements">
            <table aria-label="Événements de la période">
              <thead>
                <tr>
                  <th scope="col">Ligne</th>
                  <th scope="col">Catégorie</th>
                  <th scope="col">Début</th>
                  <th scope="col">Fin</th>
                  <th scope="col">Origine</th>
                </tr>
              </thead>
              <tbody>
                {#each evenementsVisibles as evenement (`${evenement.ligne_id}-${evenement.debut}-${evenement.source}`)}
                  <tr class:evenement-actif={evenementActif(evenement, instant)}>
                    <th scope="row">{nomsLignes.get(evenement.ligne_id) ?? evenement.ligne_id}</th>
                    <td>{CATEGORIES_EVENEMENTS[evenement.categorie].libelle}</td>
                    <td>
                      <button
                        class="date-evenement"
                        onclick={() => choisirInstant(tempsCivil(evenement.debut))}
                      >
                        {dateHeure.format(tempsCivil(evenement.debut))}
                      </button>
                    </td>
                    <td
                      >{evenement.fin
                        ? dateHeure.format(tempsCivil(evenement.fin))
                        : 'En cours'}</td
                    >
                    <td>{evenement.source === 'historique' ? 'Historique' : 'Prévisionnel'}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {:else}
          <p class="discret">Aucun événement enregistré avec ces filtres.</p>
        {/if}
      {/if}
    </section>

    <details class="carte simulees">
      <summary>Mesures simulées (courant et tension) — illustratif</summary>
      <p class="discret">
        Ces valeurs sont calculées à titre illustratif : elles ne proviennent pas de mesures.
      </p>
      {#if intervalle && instant !== null && donnees}
        <div class="courbes">
          <CourbeChronologique
            titre="Courant simulé"
            description={libelleLignes}
            unite="A"
            couleur="#07387a"
            points={mesuresTemps.courant}
            valeur={moyennesAuCurseur.courant_a}
            {intervalle}
            {instant}
            {choisirInstant}
          />
          <CourbeChronologique
            titre="Tension simulée"
            description={libelleLignes}
            unite="kV"
            couleur="#ff5e11"
            points={mesuresTemps.tension}
            valeur={moyennesAuCurseur.tension_kv}
            {intervalle}
            {instant}
            {choisirInstant}
          />
        </div>
      {/if}
      {#if mesures.length}
        <div class="entete-carte">
          <h3 id="titre-mesures-lignes">Courant et tension par ligne</h3>
          <label class="tri">
            <span id="tableau-tri-mesures">Tri</span>
            <select aria-labelledby="tableau-tri-mesures" bind:value={triMesures}>
              <option value="nom">Nom</option>
              <option value="courant">Courant décroissant</option>
              <option value="tension">Tension décroissante</option>
            </select>
          </label>
        </div>
        <div class="defilement-table">
          <table aria-label="Mesures simulées par ligne">
            <thead>
              <tr>
                <th scope="col">Ligne</th>
                <th scope="col" class="nombre">Courant (A)</th>
                <th scope="col" class="nombre">Tension (kV)</th>
                <th scope="col">État de la ligne</th>
              </tr>
            </thead>
            <tbody>
              {#each mesures as mesure (mesure.ligne.id)}
                <tr>
                  <th scope="row">{mesure.ligne.nom}</th>
                  <td class="nombre">{nombreEntier.format(mesure.courant_a)}</td>
                  <td class="nombre"
                    >{mesure.tension_kv === null
                      ? '—'
                      : nombreDecimal.format(mesure.tension_kv)}</td
                  >
                  <td class="discret">{mesure.etat ?? 'Non renseigné'}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
    </details>
  </div>
</main>

<style>
  .dashboard {
    min-width: 0;
    min-height: 0;
    overflow: auto;
    padding: 14px 8px 26px;
  }
  .contenu {
    --largeur-graduations: 3.2rem;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 14px;
    width: min(100%, 1500px);
    margin-inline: auto;
  }

  /* Carte : brique commune de toutes les sections du tableau de bord. */
  .carte {
    min-width: 0;
    padding: 16px 18px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre-douce);
  }
  .entete-dashboard,
  .entete-carte {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px 16px;
  }
  .entete-carte {
    margin-bottom: 10px;
  }
  .entete-dashboard h2 {
    margin: 0;
    color: var(--texte-titre-secondaire);
    font-size: clamp(20px, 2.2vw, 29px);
    text-transform: none;
    letter-spacing: -0.035em;
  }
  .entete-dashboard p {
    margin: 0;
    color: var(--encre-secondaire);
  }
  .entete-dashboard time {
    margin-left: 5px;
    color: var(--texte-titre-secondaire);
    font-weight: 650;
  }
  h3 {
    margin: 0;
    color: var(--texte-titre-secondaire);
    font-size: 15px;
  }
  .filtres,
  .courbes,
  .evenements {
    min-width: 0;
  }
  .entete-carte p,
  .chargement {
    margin: 3px 0 0;
  }

  /* Filtres : barre compacte. */
  .filtres {
    display: grid;
    gap: 10px;
  }
  .champs,
  .raccourcis {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: 8px 12px;
  }
  label {
    display: grid;
    gap: 4px;
    min-width: 0;
    font-size: 12px;
    font-weight: 600;
    color: var(--texte-libelle);
  }
  label input,
  label select {
    min-height: 32px;
    font-size: 13px;
    font-weight: 400;
  }
  .equipement {
    flex: 1 1 145px;
  }
  .equipement select {
    width: 100%;
  }
  .raccourcis button,
  .effacer {
    padding: 4px 11px;
    background: var(--accent-clair);
    color: var(--accent-texte);
    border: 1px solid transparent;
    border-radius: 999px;
    font-size: 12px;
  }
  .raccourcis button:hover,
  .effacer:hover {
    background: var(--accent-clair);
  }
  .chronologie {
    display: grid;
    gap: 3px;
    border-top: 1px solid var(--bordure);
    padding-top: 10px;
  }
  .entete-chronologie,
  .heure-curseur {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 5px 12px;
  }
  .frise {
    margin-left: calc(var(--largeur-graduations) + 6px);
  }
  .frise input {
    width: 100%;
    min-height: 19px;
    margin-inline: 0;
    accent-color: var(--accent);
    cursor: pointer;
  }
  .bornes {
    display: flex;
    justify-content: space-between;
    font-weight: 400;
  }

  /* Indicateurs. */
  .indicateurs {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr));
    gap: 12px;
  }
  .indicateur {
    position: relative;
    min-height: 104px;
    overflow: hidden;
    --teinte: #677891;
  }
  .indicateur::before {
    content: '';
    position: absolute;
    inset: 0 0 auto;
    height: 3px;
    background: var(--teinte);
  }
  .indicateur.puissance {
    --teinte: var(--edf-bleu-vif);
  }
  .indicateur.tension {
    --teinte: #dc3c3d;
  }
  .indicateur.risque {
    --teinte: #fbb315;
  }
  .indicateur.incident {
    --teinte: var(--comparaison);
  }
  .indicateur.consigne {
    --teinte: var(--edf-orange);
  }
  .indicateur.alerte .chiffre {
    color: var(--danger);
  }
  .indicateur h3 {
    font-size: 13px;
    font-weight: 650;
  }
  .indicateur p {
    margin: 4px 0 0;
  }
  .chiffre {
    color: var(--texte-valeur);
    font-size: 29px;
    line-height: 1.15;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.04em;
  }
  .chiffre small {
    color: var(--texte-unite);
    font-size: 14px;
    letter-spacing: 0;
  }

  /* Rangées de cartes. */
  .rangee {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }
  .rangee.principale {
    grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr);
  }
  .mini-carte {
    position: relative;
    height: 360px;
    overflow: hidden;
    border: 1px solid var(--bordure);
    border-radius: var(--rayon-moyen);
  }

  /* Classement des postes. */
  .liste-puissance {
    display: grid;
    gap: 7px;
    list-style: none;
    padding: 0;
    margin: 0;
  }
  .liste-puissance li {
    display: grid;
    grid-template-columns: minmax(5rem, 0.9fr) minmax(1.7rem, 1.4fr) minmax(4.4rem, auto);
    align-items: center;
    gap: 8px;
    min-height: 22px;
    font-size: 13px;
  }
  .liste-puissance strong {
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .barre-puissance {
    height: 8px;
    border-radius: 6px;
    background: var(--accent-clair);
    overflow: hidden;
  }
  .barre-puissance span {
    display: block;
    height: 100%;
    border-radius: inherit;
    background: linear-gradient(90deg, var(--edf-bleu), var(--edf-bleu-vif));
  }
  .lien {
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--accent-texte);
    text-align: left;
    font-weight: 600;
  }
  .lien:hover {
    text-decoration: underline;
  }

  /* Alertes. */
  .alertes {
    display: grid;
    gap: 6px;
    max-height: 250px;
    overflow: auto;
    list-style: none;
    padding: 0;
    margin: 0;
  }
  .alertes li {
    display: flex;
    flex-wrap: wrap;
    gap: 2px 8px;
    padding: 7px 10px;
    border: 1px solid var(--bordure);
    border-left: 3px solid #fbb315;
    border-radius: 8px;
    font-size: 13px;
  }
  .alertes li.critique {
    border-left-color: #dc3c3d;
    background: color-mix(in srgb, #dc3c3d 6%, var(--surface));
  }

  /* Événements. */
  .grille-evenements {
    margin-top: 12px;
  }
  .defilement-table {
    max-height: 240px;
    overflow: auto;
  }
  .evenement-actif {
    background: var(--accent-clair);
  }
  .date-evenement {
    padding: 0;
    border: 0;
    color: var(--accent-texte);
    background: transparent;
    text-decoration: underline;
    text-underline-offset: 3px;
  }

  /* Mesures simulées : repliées par défaut. */
  .simulees summary {
    cursor: pointer;
    color: var(--texte-libelle);
    font-weight: 650;
  }
  .simulees[open] summary {
    margin-bottom: 8px;
  }
  .courbes {
    display: grid;
    gap: 12px;
    margin-bottom: 14px;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    text-align: left;
  }
  th,
  td {
    padding: 7px 8px;
    border-bottom: 1px solid var(--bordure);
  }
  thead th {
    position: sticky;
    top: 0;
    background: var(--surface-2);
    color: var(--texte-libelle);
    font-weight: 650;
    white-space: nowrap;
  }
  th[scope='row'] {
    font-weight: 550;
  }
  .nombre {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .erreur {
    margin: 0;
    padding: 8px 12px;
    border: 1px solid #edc3c0;
    border-radius: var(--rayon);
    color: #8a1c13;
    background: #fff3f2;
  }
  @media (max-width: 1000px) {
    .rangee,
    .rangee.principale {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  @media (max-width: 600px) {
    .dashboard {
      padding: 10px 0 20px;
    }
    .filtres,
    .courbes,
    .evenements {
      padding: 12px 10px;
    }
    .champs label {
      flex: 1 1 135px;
    }
    label input,
    label select {
      width: 100%;
      min-height: 36px;
      font-size: 16px;
    }
    .frise input {
      min-height: 32px;
    }
    table {
      min-width: 440px;
    }
  }
</style>
