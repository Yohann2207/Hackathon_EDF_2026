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

    <section class="panneau filtres" aria-label="Filtres du tableau de bord">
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

    <section class="indicateurs" aria-label="Indicateurs">
      <article class="panneau indicateur puissance">
        <h3>Puissance consommée</h3>
        <p class="chiffre">
          {puissance === null ? '—' : nombreDecimal.format(puissance)} <small>MW</small>
        </p>
        <p class="discret">
          {semaine === null
            ? 'Référence hebdomadaire'
            : `Semaine ${semaine} · ${consommations.length} poste(s) renseigné(s)`}
        </p>
      </article>
      <article class="panneau indicateur incident">
        <h3>Incidents en cours</h3>
        <p class="chiffre">{incidents ?? '—'}</p>
        <p class="discret">
          {#if incidents !== null}
            Indicateur des états spéciaux historiques
          {:else if referenceEdf}
            Motifs d’incident absents du classeur
          {:else}
            Indicateur disponible sur l’historique
          {/if}
        </p>
      </article>
      <article class="panneau indicateur indisponible">
        <h3>Lignes indisponibles</h3>
        <p class="chiffre">{indisponibilites ?? '—'}</p>
        <p class="discret">
          {horsCouverture ? 'Date hors couverture' : 'À la date et à l’heure du curseur'}
        </p>
      </article>
      <article class="panneau indicateur consigne">
        <h3>Consignations sur la période</h3>
        <p class="chiffre">{consignations ?? '—'}</p>
        <p class="discret">
          {referenceEdf
            ? 'Travaux prévisionnels qui chevauchent la période'
            : 'Événements qui chevauchent la période'}
        </p>
      </article>
    </section>

    {#if intervalle && instant !== null && donnees}
      <section class="panneau courbes" aria-labelledby="titre-courbes">
        <div class="entete-panneau">
          <div>
            <h3 id="titre-courbes">Évolution sur la période</h3>
            <p class="discret">
              Cliquez dans une courbe ou sur une colonne pour déplacer le curseur.
            </p>
          </div>
        </div>
        <CourbeChronologique
          titre="Puissance consommée"
          description={posteChoisi
            ? (nomsPostes.get(posteChoisi) ?? posteChoisi)
            : 'Somme des postes renseignés · profil hebdomadaire'}
          unite="MW"
          couleur="#297c74"
          points={puissanceTemps}
          valeur={puissance}
          {intervalle}
          {instant}
          {choisirInstant}
        />
        <CourbeChronologique
          titre="Courant simulé"
          description={libelleLignes}
          unite="A"
          couleur="#2868a8"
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
          couleur="#865292"
          points={mesuresTemps.tension}
          valeur={moyennesAuCurseur.tension_kv}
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
      </section>
    {/if}

    <div class="grille-mesures">
      <section class="panneau mesures" aria-labelledby="titre-consommation">
        <div class="entete-panneau">
          <div>
            <h3 id="titre-consommation">Puissance par poste</h3>
            <p class="discret">
              {referenceEdf
                ? 'Valeurs hebdomadaires de référence du classeur EDF.'
                : 'Valeurs hebdomadaires de référence de la base.'}
            </p>
          </div>
        </div>
        {#if consommations.length}
          <ul class="liste-puissance">
            {#each consommations as mesure (mesure.poste_id)}
              <li>
                <span class="nom-poste">{nomsPostes.get(mesure.poste_id) ?? mesure.poste_id}</span>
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

      <section class="panneau mesures" aria-labelledby="titre-mesures-lignes">
        <div class="entete-panneau">
          <div>
            <h3 id="titre-mesures-lignes">Courant et tension par ligne</h3>
            <p class="discret">Courant et tension simulés, à titre illustratif.</p>
          </div>
          <label class="tri">
            <span id="tableau-tri-mesures">Tri</span>
            <select aria-labelledby="tableau-tri-mesures" bind:value={triMesures}>
              <option value="nom">Nom</option>
              <option value="courant">Courant décroissant</option>
              <option value="tension">Tension décroissante</option>
            </select>
          </label>
        </div>
        {#if mesures.length}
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
      </section>
    </div>

    <section class="panneau evenements" aria-labelledby="titre-evenements">
      <div class="entete-panneau">
        <div>
          <h3 id="titre-evenements">Événements sur la période</h3>
          <p class="discret">Les événements actifs au curseur sont surlignés.</p>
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
  .entete-dashboard,
  .entete-panneau {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px 16px;
  }
  .entete-dashboard h2 {
    margin: 0;
    color: #172941;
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
    color: #172941;
    font-weight: 650;
  }
  .filtres,
  .courbes,
  .mesures,
  .evenements {
    min-width: 0;
    padding: 15px 16px;
  }
  .filtres {
    display: grid;
    gap: 12px;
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
    color: #41526a;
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
  .raccourcis button {
    background: #f2f6fb;
    font-size: 12px;
  }
  .raccourcis button:hover {
    background: var(--accent-clair);
  }
  .chronologie {
    display: grid;
    gap: 3px;
    border-top: 1px solid #e8edf2;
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
  .indicateurs,
  .grille-mesures {
    display: grid;
    gap: 12px;
  }
  .indicateurs {
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 205px), 1fr));
  }
  .indicateur {
    min-height: 102px;
    padding: 12px 14px;
    border-left: 3px solid #677891;
  }
  .indicateur.puissance {
    border-left-color: #22746c;
  }
  .indicateur.incident {
    border-left-color: #994980;
  }
  .indicateur.consigne {
    border-left-color: #be711f;
  }
  h3 {
    margin: 0;
    color: #172941;
    font-size: 15px;
  }
  .indicateur h3 {
    font-size: 13px;
    font-weight: 650;
  }
  .indicateur p,
  .entete-panneau p,
  .chargement {
    margin: 4px 0 0;
  }
  .chiffre {
    color: #132d4f;
    font-size: 29px;
    line-height: 1.15;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.04em;
  }
  .chiffre small {
    color: #445872;
    font-size: 14px;
    letter-spacing: 0;
  }
  .grille-mesures {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr);
  }
  .entete-panneau {
    margin-bottom: 12px;
  }
  .liste-puissance {
    display: grid;
    gap: 7px;
    max-height: 230px;
    overflow: auto;
    list-style: none;
    padding: 0 6px 0 0;
    margin: 0;
  }
  .liste-puissance li {
    display: grid;
    grid-template-columns: minmax(4rem, 0.9fr) minmax(1.7rem, 1.4fr) minmax(4.4rem, auto);
    align-items: center;
    gap: 8px;
    min-height: 21px;
    font-size: 13px;
  }
  .liste-puissance strong {
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .barre-puissance {
    height: 7px;
    border-radius: 6px;
    background: #e8f1ef;
    overflow: hidden;
  }
  .barre-puissance span {
    display: block;
    height: 100%;
    border-radius: inherit;
    background: #297c74;
  }
  .defilement-table {
    max-height: 230px;
    overflow: auto;
  }
  .grille-evenements {
    margin-top: 12px;
  }
  .courbes {
    display: grid;
    gap: 12px;
  }
  .courbes .entete-panneau {
    margin-bottom: 0;
  }
  .evenement-actif {
    background: var(--accent-clair);
  }
  .date-evenement {
    padding: 0;
    border: 0;
    color: var(--accent);
    background: transparent;
    text-decoration: underline;
    text-underline-offset: 3px;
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
    border-bottom: 1px solid #edf0f4;
  }
  thead th {
    position: sticky;
    top: 0;
    background: #f2f6fb;
    color: #41526a;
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
  @media (max-width: 900px) {
    .grille-mesures {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  @media (max-width: 600px) {
    .dashboard {
      padding: 10px 0 20px;
    }
    .filtres,
    .courbes,
    .mesures,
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
