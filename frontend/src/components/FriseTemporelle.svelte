<!--
  Frise temporelle : choix de la date et de l'heure, zoomable jusqu'à l'heure, pas de ±1 h / ±1 jour,
  saut au changement précédent ou suivant, curseur limité à l'année sélectionnée.
  Les fenêtres de contraintes actives sont affichées comme des repères cliquables.
-->
<script lang="ts">
  import { SvelteDate } from 'svelte/reactivity';
  import { lireTexteVocalement } from '../lib/accessibilite.svelte';
  import { accesLocal } from '../lib/accesLocal.svelte';
  import { app, deplacer, revenirAMaintenant } from '../lib/etat.svelte';
  import {
    decaler,
    ecartHeures,
    formaterDateHeure,
    formaterPeriode,
    versChaine,
  } from '../lib/temps';

  const ZOOM_MIN = 1;
  const ZOOM_MAX = 1000;
  const DEBUT_REPERES = 43;
  const HAUTEUR_LIGNE_REPERE = 10;
  const HAUTEUR_REPERE = 8;
  type NiveauGravite = 'critique' | 'attention' | 'info';
  const ORDRE_GRAVITES: NiveauGravite[] = ['critique', 'attention', 'info'];
  const FORMAT_MOIS = new Intl.DateTimeFormat('fr-FR', { month: 'short' });
  const FORMAT_JOUR_MOIS = new Intl.DateTimeFormat('fr-FR', {
    day: 'numeric',
    month: 'short',
  });

  const config = $derived(app.config);
  const couverture = $derived(config?.couverture_reference);
  const anneeSelectionnee = $derived(Number(app.instant.slice(0, 4)) || 2025);
  const anneesDisponibles = $derived.by(() => {
    if (!config) return [2025];
    if (accesLocal.horsConnexion && accesLocal.plage) {
      const debut = Number(accesLocal.plage.debut.slice(0, 4));
      const fin = Number(accesLocal.plage.fin.slice(0, 4));
      return Array.from({ length: fin - debut }, (_, index) => debut + index);
    }
    const dates = [
      config.periodes.debut,
      config.periodes.fin,
      config.transits.debut,
      config.transits.fin,
      config.maintenant,
      ...Object.values(couverture ?? {}).flatMap((plages) =>
        plages.flatMap(({ debut, fin }) => [debut, fin]),
      ),
    ].filter((date): date is string => Boolean(date));
    const annees = dates.map((date) => Number(date.slice(0, 4)));
    const debut = Math.min(2025, ...annees);
    const fin = Math.max(2025, ...annees);
    return Array.from({ length: fin - debut + 1 }, (_, index) => debut + index);
  });

  /** Bornes fixes du curseur : du premier au dernier instant de l'année sélectionnée. */
  const bornes = $derived.by(() => {
    if (!config || !app.instant) return null;
    return {
      debut: `${anneeSelectionnee}-01-01T00:00`,
      fin: `${anneeSelectionnee + 1}-01-01T00:00`,
    };
  });
  const totalHeures = $derived(bornes ? Math.max(1, ecartHeures(bornes.debut, bornes.fin)) : 1);
  const derniereHeure = $derived(Math.max(0, Math.round(totalHeures) - 1));
  let zoomNiveau = $state(1);
  let centreVueHeures = $state(0);
  let anneeVue = $state<number | undefined>();
  let instantVue = $state<string | undefined>();
  const etendueVueHeures = $derived(totalHeures / zoomNiveau);
  const debutVueHeures = $derived(
    Math.max(0, Math.min(totalHeures - etendueVueHeures, centreVueHeures - etendueVueHeures / 2)),
  );
  const finVueHeures = $derived(debutVueHeures + etendueVueHeures);
  const positionHeures = $derived(
    bornes ? Math.min(derniereHeure, Math.max(0, ecartHeures(bornes.debut, app.instant))) : 0,
  );
  const debutCurseur = $derived(Math.max(0, Math.floor(debutVueHeures)));
  const finCurseur = $derived(Math.min(derniereHeure, Math.ceil(finVueHeures)));
  const valeurCurseur = $derived(
    Math.min(finCurseur, Math.max(debutCurseur, Math.round(positionHeures))),
  );
  const pourcentCurseur = $derived(
    ((valeurCurseur - debutCurseur) / Math.max(1, finCurseur - debutCurseur)) * 100,
  );
  const maintenantDansAnnee = $derived(
    bornes && config
      ? bornes.debut <= config.maintenant.slice(0, 16) &&
          config.maintenant.slice(0, 16) < bornes.fin
      : false,
  );
  const positionMaintenant = $derived(
    bornes && config ? ecartHeures(bornes.debut, config.maintenant) : 0,
  );
  const maintenantVisible = $derived(
    maintenantDansAnnee &&
      positionMaintenant >= debutVueHeures &&
      positionMaintenant <= finVueHeures,
  );
  const pourcentMaintenant = $derived(
    maintenantVisible ? ((positionMaintenant - debutVueHeures) / etendueVueHeures) * 100 : 0,
  );
  const granularite = $derived(
    zoomNiveau < 4 ? 'mois' : zoomNiveau < 20 ? 'semaine' : zoomNiveau < 500 ? 'jour' : 'heure',
  );
  const graduations = $derived.by(() => {
    if (!bornes) return [];
    const annee = anneeSelectionnee;
    const dates: { date: SvelteDate; heures?: number }[] = [];
    if (granularite === 'mois') {
      for (let mois = 0; mois < 12; mois++) {
        dates.push({ date: new SvelteDate(annee, mois, 1) });
      }
    } else if (granularite === 'semaine') {
      const premierJour = new SvelteDate(annee, 0, 1);
      dates.push({ date: premierJour });
      const joursJusquaLundi = (8 - premierJour.getDay()) % 7 || 7;
      for (
        let date = new SvelteDate(annee, 0, 1 + joursJusquaLundi);
        date.getFullYear() === annee;
        date.setDate(date.getDate() + 7)
      ) {
        dates.push({ date: new SvelteDate(date) });
      }
    } else if (granularite === 'jour') {
      const premierJour = Math.max(1, Math.floor(debutVueHeures / 24) + 1);
      const dernierJour = Math.min(366, Math.ceil(finVueHeures / 24) + 1);
      for (let jour = premierJour; jour <= dernierJour; jour++) {
        const date = new SvelteDate(annee, 0, jour);
        if (date.getFullYear() === annee) dates.push({ date });
      }
    } else {
      const debutHeure = Math.max(0, Math.floor(debutVueHeures));
      const finHeure = Math.min(Math.ceil(totalHeures) - 1, Math.ceil(finVueHeures));
      const debutAnnee = new SvelteDate(annee, 0, 1).getTime();
      for (let heure = debutHeure; heure <= finHeure; heure++) {
        dates.push({
          date: new SvelteDate(debutAnnee + heure * 3_600_000),
          heures: heure,
        });
      }
    }

    return dates.flatMap(({ date, heures: heureTick }) => {
      const heures = heureTick ?? ecartHeures(bornes.debut, versChaine(date));
      if (heures < debutVueHeures || heures > finVueHeures) return [];
      const etiquette =
        granularite === 'mois'
          ? FORMAT_MOIS.format(date)
          : granularite === 'semaine'
            ? FORMAT_JOUR_MOIS.format(date)
            : granularite === 'jour'
              ? date.getDate() === 1
                ? FORMAT_JOUR_MOIS.format(date)
                : String(date.getDate())
              : date.getHours() === 0
                ? FORMAT_JOUR_MOIS.format(date)
                : `${String(date.getHours()).padStart(2, '0')} h`;
      return [
        {
          cle: `${date.getTime()}`,
          gauche: ((heures - debutVueHeures) / etendueVueHeures) * 100,
          etiquette,
          debut: heures === 0,
          fin: heures >= totalHeures,
        },
      ];
    });
  });

  $effect(() => {
    const instant = app.instant;
    if (anneeVue === undefined || anneeVue !== anneeSelectionnee) {
      anneeVue = anneeSelectionnee;
      instantVue = instant;
      zoomNiveau = ZOOM_MIN;
      centreVueHeures = positionHeures;
      return;
    }
    if (instant !== instantVue) {
      instantVue = instant;
      if (positionHeures < debutVueHeures || positionHeures > finVueHeures) {
        centreVueHeures = positionHeures;
      }
    }
  });

  const reperes = $derived.by(() => {
    if (!bornes || !config) return [];
    const groupes: Record<NiveauGravite, { debut: number; fin: number }[]> = {
      critique: [],
      attention: [],
      info: [],
    };
    for (const fenetre of app.fenetresContraintes) {
      const { contrainte } = fenetre;
      const niveau = niveauGravite(contrainte.gravite);
      if (!niveau) continue;
      const debutEvenement = ecartHeures(bornes.debut, fenetre.debut);
      const finEvenement = ecartHeures(bornes.debut, fenetre.fin);
      if (
        finEvenement <= debutVueHeures ||
        debutEvenement >= finVueHeures ||
        debutEvenement >= totalHeures ||
        finEvenement <= 0
      ) {
        continue;
      }
      groupes[niveau].push({
        debut: Math.max(0, debutVueHeures, debutEvenement),
        fin: Math.min(totalHeures, finVueHeures, finEvenement),
      });
    }

    const niveauxVisibles = ORDRE_GRAVITES.filter((niveau) => groupes[niveau].length > 0);
    return niveauxVisibles.flatMap((niveau, ligne) => {
      const intervalles = groupes[niveau].sort((a, b) => a.debut - b.debut || a.fin - b.fin);
      const fusionnes: { debut: number; fin: number }[] = [];
      for (const intervalle of intervalles) {
        const precedent = fusionnes.at(-1);
        if (precedent && intervalle.debut <= precedent.fin) {
          precedent.fin = Math.max(precedent.fin, intervalle.fin);
        } else {
          fusionnes.push({ ...intervalle });
        }
      }

      return fusionnes.map((intervalle) => {
        const gauche = ((intervalle.debut - debutVueHeures) / etendueVueHeures) * 100;
        const debut = decaler(bornes.debut, Math.floor(intervalle.debut));
        const fin = decaler(bornes.debut, Math.ceil(intervalle.fin));
        const libelle = config.gravites[niveau]?.libelle ?? niveau;
        return {
          cle: `${niveau}-${intervalle.debut}`,
          debutVisible: intervalle.debut,
          finVisible: intervalle.fin,
          gauche,
          largeur: Math.min(
            100 - gauche,
            Math.max(0.25, ((intervalle.fin - intervalle.debut) / etendueVueHeures) * 100),
          ),
          ligne,
          couleur: couleurGravite(niveau),
          titre: `${libelle} active ${formaterPeriode(debut, fin)}`,
        };
      });
    });
  });
  const nombreLignesReperes = $derived(
    reperes.reduce((maximum, repere) => Math.max(maximum, repere.ligne + 1), 0),
  );
  const positionDate = $derived(
    nombreLignesReperes ? DEBUT_REPERES + nombreLignesReperes * HAUTEUR_LIGNE_REPERE + 3 : 49,
  );
  const hauteurPiste = $derived(Math.max(72, positionDate + 23));

  function couleurGravite(gravite: string): string {
    const id = gravite.toLocaleLowerCase();
    const couleur = config?.gravites[gravite]?.couleur;
    if (id === 'critique' || id === 'critical') return couleur ?? '#dc3c3d';
    if (id === 'attention' || id === 'warn' || id === 'warning') return couleur ?? '#fbb315';
    if (id === 'info' || id === 'information' || id === 'informations') return couleur ?? '#257de0';
    return couleur ?? '#257de0';
  }

  function niveauGravite(gravite: string): NiveauGravite | null {
    const id = gravite.toLocaleLowerCase();
    if (id === 'critique' || id === 'critical') return 'critique';
    if (id === 'attention' || id === 'warn' || id === 'warning') return 'attention';
    if (id === 'info' || id === 'information' || id === 'informations') return 'info';
    return null;
  }

  function surRepere(event: MouseEvent) {
    if (!bornes) return;
    const piste =
      event.currentTarget instanceof HTMLElement ? event.currentTarget.parentElement : null;
    if (!piste) return;
    const { left, width } = piste.getBoundingClientRect();
    if (!width) return;
    const fraction = Math.max(0, Math.min(1, (event.clientX - left) / width));
    const heures = Math.round(debutVueHeures + fraction * etendueVueHeures);
    app.instant = decaler(bornes.debut, Math.min(derniereHeure, heures));
  }

  const plagesSource = $derived.by(() => {
    if (!bornes || !couverture) return [];
    return Object.entries(couverture).flatMap(([source, plages]) =>
      plages.flatMap((plage) => {
        const debutPlage = ecartHeures(bornes.debut, plage.debut);
        const finPlage = ecartHeures(bornes.debut, plage.fin);
        if (
          debutPlage >= finVueHeures ||
          finPlage <= debutVueHeures ||
          debutPlage >= totalHeures ||
          finPlage <= 0
        ) {
          return [];
        }
        const debut = Math.max(0, debutVueHeures, debutPlage);
        const fin = Math.min(totalHeures, finVueHeures, finPlage);
        return [
          {
            cle: `${source}-${plage.debut}`,
            gauche: ((debut - debutVueHeures) / etendueVueHeures) * 100,
            largeur: ((fin - debut) / etendueVueHeures) * 100,
            couleur: source === 'historique' ? 'var(--historique)' : 'var(--previsionnel)',
          },
        ];
      }),
    );
  });

  function surAnneeChoisie(evenement: Event) {
    const annee = Number((evenement.currentTarget as HTMLSelectElement).value);
    app.instant = `${annee}-01-01T00:00`;
  }

  function zoomer(facteur: number, ancreHeures = positionHeures, positionRelative?: number) {
    const nouveauZoom = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, zoomNiveau * facteur));
    const ratio = Math.min(
      1,
      Math.max(0, positionRelative ?? (ancreHeures - debutVueHeures) / etendueVueHeures),
    );
    const nouvelleEtendue = totalHeures / nouveauZoom;
    const nouveauDebut = Math.max(
      0,
      Math.min(totalHeures - nouvelleEtendue, ancreHeures - ratio * nouvelleEtendue),
    );
    zoomNiveau = nouveauZoom;
    centreVueHeures = nouveauDebut + nouvelleEtendue / 2;
  }

  function reinitialiserZoom() {
    zoomNiveau = ZOOM_MIN;
    centreVueHeures = positionHeures;
  }

  function surMolette(evenement: WheelEvent) {
    if (!bornes) return;
    evenement.preventDefault();
    if (evenement.shiftKey || Math.abs(evenement.deltaX) > Math.abs(evenement.deltaY)) {
      const delta = evenement.shiftKey ? evenement.deltaY || evenement.deltaX : evenement.deltaX;
      const piste = evenement.currentTarget as HTMLElement;
      const decalage = (delta / Math.max(1, piste.clientWidth)) * etendueVueHeures * 1.5;
      const nouvellePosition = Math.min(
        derniereHeure,
        Math.max(0, Math.round(positionHeures + decalage)),
      );
      app.instant = decaler(bornes.debut, nouvellePosition);
      return;
    }

    const delta =
      evenement.deltaMode === WheelEvent.DOM_DELTA_LINE
        ? evenement.deltaY * 16
        : evenement.deltaMode === WheelEvent.DOM_DELTA_PAGE
          ? evenement.deltaY * window.innerHeight
          : evenement.deltaY;
    if (delta !== 0) {
      const piste = evenement.currentTarget as HTMLElement;
      const rectangle = piste.getBoundingClientRect();
      const positionRelative = Math.min(
        1,
        Math.max(0, (evenement.clientX - rectangle.left) / Math.max(1, rectangle.width)),
      );
      const ancreHeures = debutVueHeures + positionRelative * etendueVueHeures;
      zoomer(Math.exp(-delta * 0.002), ancreHeures, positionRelative);
    }
  }

  function surCurseur(evenement: Event) {
    if (!bornes) return;
    const heures = Number((evenement.currentTarget as HTMLInputElement).value);
    app.instant = decaler(bornes.debut, heures);
  }

  function annoncerDateChoisie(): void {
    lireTexteVocalement(`Date choisie : ${formaterDateHeure(app.instant)}`);
  }

  /** Saute au début ou à la fin de période la plus proche, dans le sens demandé. */
  function changementVoisin(sens: 1 | -1) {
    const instants = app.evenements
      .flatMap((e) => [e.debut, e.fin])
      .filter((d): d is string => Boolean(d))
      .map((d) => d.slice(0, 16))
      .sort();
    const cible =
      sens > 0
        ? instants.find((t) => t > app.instant)
        : instants.reverse().find((t) => t < app.instant);
    if (cible) app.instant = cible;
  }

  // --- Lecture automatique (« time-lapse ») ---------------------------------------------------

  /** Vitesses proposées : heures simulées par pas (un pas toutes les `PAS_LECTURE_MS`). */
  const VITESSES_LECTURE = [
    { heures: 6, libelle: '6 h / pas' },
    { heures: 24, libelle: '1 jour / pas' },
    { heures: 72, libelle: '3 jours / pas' },
    { heures: 168, libelle: '1 semaine / pas' },
  ];
  const PAS_LECTURE_MS = 600;
  let lecture = $state(false);
  let vitesseLecture = $state(24);

  /**
   * Fait avancer l'instant à intervalle régulier ; s'arrête en fin d'année et quitte la lecture
   * si la frise disparaît. Un pas est sauté tant que la situation précédente se charge, pour
   * ne pas empiler de requêtes.
   */
  $effect(() => {
    if (!lecture) return;
    const minuterie = setInterval(() => {
      if (!bornes || app.chargement) return;
      const suivant = decaler(app.instant, vitesseLecture);
      if (suivant >= bornes.fin) {
        lecture = false;
        return;
      }
      app.instant = suivant;
    }, PAS_LECTURE_MS);
    return () => clearInterval(minuterie);
  });
</script>

{#if config && bornes}
  <div class="frise panneau">
    <div class="commandes">
      <label class="selection-annee">
        Année
        <select value={anneeSelectionnee} onchange={surAnneeChoisie} aria-label="Année de la frise">
          {#each anneesDisponibles as annee (annee)}
            <option value={annee}>{annee}</option>
          {/each}
        </select>
      </label>
      <div class="zoom-commandes" aria-label="Zoom de la frise">
        <button onclick={() => zoomer(1 / 1.5)} aria-label="Dézoomer la frise" title="Dézoomer">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="10.5" cy="10.5" r="6.5"></circle>
            <path d="m15.5 15.5 5 5M7.5 10.5h6"></path>
          </svg>
        </button>
        <button onclick={() => zoomer(1.5)} aria-label="Zoomer sur la date choisie" title="Zoomer">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="10.5" cy="10.5" r="6.5"></circle>
            <path d="m15.5 15.5 5 5M7.5 10.5h6M10.5 7.5v6"></path>
          </svg>
        </button>
        <button onclick={reinitialiserZoom} title="Afficher l'année entière">Année entière</button>
      </div>
      <input
        type="datetime-local"
        bind:value={app.instant}
        step="3600"
        aria-label="Date et heure observées"
        onchange={annoncerDateChoisie}
      />
      <button
        class="lecture"
        class:active={lecture}
        onclick={() => (lecture = !lecture)}
        aria-pressed={lecture}
        title={lecture ? 'Mettre la lecture en pause' : 'Lire : faire défiler le temps'}
      >
        {lecture ? '⏸ Pause' : '▶ Lecture'}
      </button>
      <select
        bind:value={vitesseLecture}
        aria-label="Vitesse de lecture"
        title="Vitesse de lecture"
      >
        {#each VITESSES_LECTURE as vitesse (vitesse.heures)}
          <option value={vitesse.heures}>{vitesse.libelle}</option>
        {/each}
      </select>
      <button onclick={() => changementVoisin(-1)} title="Changement précédent">⏮</button>
      <button onclick={() => deplacer(-24)} title="Reculer d'un jour">−1 j</button>
      <button onclick={() => deplacer(-1)} title="Reculer d'une heure">−1 h</button>
      <button onclick={revenirAMaintenant} title="Revenir à maintenant">Maintenant</button>
      <button onclick={() => deplacer(1)} title="Avancer d'une heure">+1 h</button>
      <button onclick={() => deplacer(24)} title="Avancer d'un jour">+1 j</button>
      <button onclick={() => changementVoisin(1)} title="Changement suivant">⏭</button>
      {#if app.etat}
        <span class="pastille {app.etat.temporalite ?? 'non-couverte'}">
          {app.etat.temporalite === null
            ? 'Date non couverte'
            : app.etat.temporalite === 'historique'
              ? 'Historique'
              : 'Prévisionnel'}
        </span>
      {/if}
    </div>

    <div
      class="piste"
      style:height="{hauteurPiste}px"
      onwheel={surMolette}
      role="group"
      aria-label="Frise temporelle zoomable"
    >
      <div class="graduations" aria-hidden="true">
        {#each graduations as graduation (graduation.cle)}
          <div
            class="graduation"
            class:debut={graduation.debut}
            class:fin={graduation.fin}
            style:left="{graduation.gauche}%"
          >
            <span>{graduation.etiquette}</span>
          </div>
        {/each}
      </div>
      <div
        class="fond"
        style:background={couverture
          ? 'var(--plan)'
          : `linear-gradient(to right, var(--historique) ${pourcentMaintenant}%, var(--previsionnel) ${pourcentMaintenant}%)`}
      ></div>
      {#each plagesSource as plage (plage.cle)}
        <div
          class="plage-source"
          style:left="{plage.gauche}%"
          style:width="{plage.largeur}%"
          style:background={plage.couleur}
        ></div>
      {/each}
      {#each reperes as repere (repere.cle)}
        <button
          class="repere"
          style:left="{repere.gauche}%"
          style:width="{repere.largeur}%"
          style:top="{DEBUT_REPERES + repere.ligne * HAUTEUR_LIGNE_REPERE}px"
          style:height="{HAUTEUR_REPERE}px"
          style:background={repere.couleur}
          title={repere.titre}
          aria-label={repere.titre}
          onclick={surRepere}
        ></button>
      {/each}
      {#if maintenantVisible}
        <div class="maintenant" style:left="{pourcentMaintenant}%" title="Maintenant"></div>
      {/if}
      <input
        class="curseur"
        type="range"
        min={debutCurseur}
        max={finCurseur}
        step="1"
        value={valeurCurseur}
        oninput={surCurseur}
        onchange={annoncerDateChoisie}
        aria-label="Position dans le temps"
      />
      <output
        class="date-courante"
        class:debut={pourcentCurseur < 18}
        class:fin={pourcentCurseur > 82}
        style:left="{pourcentCurseur}%"
        style:top="{positionDate}px"
        title={formaterDateHeure(app.instant)}>{formaterDateHeure(app.instant)}</output
      >
    </div>
  </div>
{/if}

<style>
  .frise {
    display: grid;
    gap: 12px;
  }
  .commandes {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
  }
  .selection-annee {
    display: flex;
    align-items: center;
    gap: 4px;
  }
  .zoom-commandes {
    display: flex;
    gap: 4px;
  }
  .zoom-commandes button {
    min-width: 32px;
    height: 32px;
    display: grid;
    place-items: center;
    padding: 4px;
  }
  .zoom-commandes svg {
    width: 18px;
    height: 18px;
    fill: none;
    stroke: currentColor;
    stroke-linecap: round;
    stroke-linejoin: round;
    stroke-width: 2;
  }
  .pastille.historique {
    background: var(--historique);
  }
  .pastille.previsionnel {
    background: var(--previsionnel);
    color: var(--comparaison);
  }
  .pastille.non-couverte {
    background: var(--plan);
    color: var(--encre-secondaire);
  }
  .lecture.active {
    background: var(--accent-secondaire);
  }
  .piste,
  .piste input[type='range'] {
    cursor: ew-resize;
  }
  .piste {
    position: relative;
    height: 72px;
    touch-action: pan-y;
  }
  .fond {
    position: absolute;
    inset-inline: 0;
    top: 26px;
    height: 10px;
    border: 1px solid var(--bordure);
    border-radius: 6px;
  }
  .repere {
    position: absolute;
    top: 23px;
    height: 16px;
    padding: 0;
    border: none;
    border-radius: 2px;
    opacity: 0.85;
    z-index: 5;
  }
  .plage-source {
    position: absolute;
    top: 27px;
    height: 8px;
    border-radius: 6px;
    z-index: 1;
  }
  .graduations {
    position: absolute;
    inset: 0;
    pointer-events: none;
    z-index: 1;
  }
  .graduation {
    position: absolute;
    top: 16px;
    width: 1px;
    height: 22px;
    background: var(--encre-secondaire);
    opacity: 0.65;
  }
  .graduation span {
    position: absolute;
    top: -16px;
    left: 4px;
    color: var(--encre-secondaire);
    font-size: 11px;
    line-height: 14px;
    white-space: nowrap;
  }
  .graduation.debut span {
    left: 0;
  }
  .graduation.fin span {
    left: 0;
    transform: translateX(-100%);
  }
  .maintenant {
    position: absolute;
    top: 18px;
    height: 20px;
    width: 2px;
    background: var(--encre);
    z-index: 3;
    pointer-events: none;
  }
  .curseur {
    position: absolute;
    top: 16px;
    left: 0;
    width: 100%;
    height: 28px;
    margin: 0;
    padding: 0;
    border: 0;
    appearance: none;
    background: transparent;
    z-index: 4;
    pointer-events: auto;
  }
  .curseur::-webkit-slider-runnable-track {
    height: 6px;
    background: transparent;
  }
  .curseur::-moz-range-track {
    height: 6px;
    background: transparent;
  }
  .curseur::-webkit-slider-thumb {
    width: 18px;
    height: 18px;
    margin-top: -6px;
    appearance: none;
    border: 2px solid var(--surface);
    border-radius: 50%;
    background: var(--accent-hover);
    box-shadow: 0 1px 4px rgb(0 0 0 / 0.3);
    pointer-events: auto;
  }
  .curseur::-moz-range-thumb {
    width: 14px;
    height: 14px;
    border: 2px solid var(--surface);
    border-radius: 50%;
    background: var(--accent-hover);
    box-shadow: 0 1px 4px rgb(0 0 0 / 0.3);
    pointer-events: auto;
  }
  .date-courante {
    position: absolute;
    top: 49px;
    z-index: 5;
    display: block;
    width: max-content;
    max-width: 70%;
    padding: 2px 6px;
    overflow: hidden;
    border: 1px solid var(--bordure);
    border-radius: 4px;
    background: var(--surface);
    color: var(--encre);
    font-size: 11px;
    line-height: 16px;
    text-overflow: ellipsis;
    white-space: nowrap;
    transform: translateX(-50%);
    pointer-events: none;
  }
  .date-courante.debut {
    transform: none;
  }
  .date-courante.fin {
    transform: translateX(-100%);
  }
  @media (max-width: 600px) {
    .commandes button,
    .commandes input,
    .selection-annee select {
      min-height: 36px;
    }
    .instant {
      margin-left: 0;
    }
    .piste {
      height: 55px;
    }
    .fond,
    .plage-source {
      inset-block: 9px auto;
      height: 12px;
    }
    .maintenant {
      bottom: 30px;
    }
    .curseur {
      top: 26px;
      height: 29px;
      background: var(--surface);
      pointer-events: auto;
    }
  }
</style>
