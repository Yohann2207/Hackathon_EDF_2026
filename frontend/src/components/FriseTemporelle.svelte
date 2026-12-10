<!--
  Frise temporelle (onglet Exploration) : choix de la date et de l'heure, zoomable jusqu'à
  l'heure, pas de ±1 h / ±1 jour, saut au changement précédent ou suivant, lecture automatique,
  curseur limité à l'année sélectionnée. Les fenêtres de contraintes actives sont affichées
  comme des repères cliquables. Version compacte : la piste peut être repliée (choix mémorisé)
  et la date ne s'affiche près du curseur qu'au survol, au clavier ou pendant la lecture.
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
  /** Position (pixels) de la première rangée de repères, sous le curseur. */
  const DEBUT_REPERES = 27;
  const HAUTEUR_LIGNE_REPERE = 7;
  const HAUTEUR_REPERE = 5;
  /** Clé du navigateur qui mémorise si la piste est repliée. */
  const CLE_PISTE = 'reseau-htb-frise-piste';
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
  /** Hauteur de la piste : graduations et curseur, puis une rangée par niveau de gravité. */
  const hauteurPiste = $derived(
    nombreLignesReperes
      ? DEBUT_REPERES + nombreLignesReperes * HAUTEUR_LIGNE_REPERE
      : DEBUT_REPERES - 2,
  );

  let pisteVisible = $state(lirePisteVisible());

  function lirePisteVisible(): boolean {
    try {
      return localStorage.getItem(CLE_PISTE) !== 'repliee';
    } catch {
      return true; // stockage indisponible : piste affichée
    }
  }

  /** Replie ou déplie la piste (la carte gagne alors de la hauteur). */
  function basculerPiste() {
    pisteVisible = !pisteVisible;
    try {
      localStorage.setItem(CLE_PISTE, pisteVisible ? 'visible' : 'repliee');
    } catch {
      // Stockage indisponible : le choix vaut pour la session.
    }
  }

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

  // --- Raccourcis clavier ---------------------------------------------------------------------

  /** Éléments où les flèches ont déjà un sens (champs, curseurs, poignées, groupes d'options). */
  const ZONES_FLECHES =
    'input, select, textarea, [contenteditable="true"], [role="separator"], [role="slider"], ' +
    '[role="radiogroup"], [role="tablist"]';
  /** Éléments qu'Espace active déjà. */
  const ZONES_ESPACE =
    'input, select, textarea, button, a, summary, [contenteditable="true"], [role="button"], ' +
    '[role="switch"], [role="tab"], [role="radio"]';

  /**
   * ← / → : une heure ; Maj + ← / → : un jour ; Espace : lecture ou pause. Sans effet dans un
   * champ, sur une commande qui utilise déjà ces touches, ou quand une fenêtre modale est ouverte.
   */
  function raccourcisClavier(evenement: KeyboardEvent) {
    if (evenement.defaultPrevented || evenement.ctrlKey || evenement.metaKey || evenement.altKey) {
      return;
    }
    if (document.querySelector('dialog[open], [aria-modal="true"]')) return;
    const cible = evenement.target instanceof Element ? evenement.target : null;
    if (evenement.key === 'ArrowRight' || evenement.key === 'ArrowLeft') {
      if (cible?.closest(ZONES_FLECHES)) return;
      evenement.preventDefault();
      deplacer((evenement.key === 'ArrowRight' ? 1 : -1) * (evenement.shiftKey ? 24 : 1));
    } else if (evenement.key === ' ') {
      if (cible?.closest(ZONES_ESPACE)) return;
      evenement.preventDefault();
      lecture = !lecture;
    }
  }
</script>

<svelte:window onkeydown={raccourcisClavier} />

{#if config && bornes}
  <div class="frise panneau" class:repliee={!pisteVisible}>
    <div class="commandes">
      <div class="instant-choisi">
        <select
          class="annee"
          value={anneeSelectionnee}
          onchange={surAnneeChoisie}
          aria-label="Année de la frise"
          title="Année affichée sur la frise"
        >
          {#each anneesDisponibles as annee (annee)}
            <option value={annee}>{annee}</option>
          {/each}
        </select>
        <input
          class="champ-date"
          type="datetime-local"
          bind:value={app.instant}
          step="3600"
          aria-label="Date et heure observées"
          onchange={annoncerDateChoisie}
        />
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

      <div class="groupe lecteur" role="group" aria-label="Navigation dans le temps">
        <button
          class="fantome icone"
          onclick={() => changementVoisin(-1)}
          title="Changement précédent"
          aria-label="Aller au changement précédent"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 9 12l9 6V6ZM6 6v12" /></svg>
        </button>
        <button class="fantome" onclick={() => deplacer(-24)} title="Reculer d'un jour (Maj + ←)"
          >−1 j</button
        >
        <button class="fantome" onclick={() => deplacer(-1)} title="Reculer d'une heure (←)"
          >−1 h</button
        >
        <button
          class="lecture"
          class:active={lecture}
          onclick={() => (lecture = !lecture)}
          aria-pressed={lecture}
          aria-label={lecture ? 'Mettre la lecture en pause' : 'Lire : faire défiler le temps'}
          title={lecture
            ? 'Mettre la lecture en pause (Espace)'
            : 'Lire : faire défiler le temps (Espace)'}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d={lecture ? 'M8 5v14M16 5v14' : 'M8 5.5v13l10.5-6.5L8 5.5Z'} />
          </svg>
        </button>
        <button class="fantome" onclick={() => deplacer(1)} title="Avancer d'une heure (→)"
          >+1 h</button
        >
        <button class="fantome" onclick={() => deplacer(24)} title="Avancer d'un jour (Maj + →)"
          >+1 j</button
        >
        <button
          class="fantome icone"
          onclick={() => changementVoisin(1)}
          title="Changement suivant"
          aria-label="Aller au changement suivant"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 9 6-9 6V6Zm12 0v12" /></svg>
        </button>
      </div>
      <select
        class="vitesse"
        bind:value={vitesseLecture}
        aria-label="Vitesse de lecture"
        title="Vitesse de lecture"
      >
        {#each VITESSES_LECTURE as vitesse (vitesse.heures)}
          <option value={vitesse.heures}>{vitesse.libelle}</option>
        {/each}
      </select>
      <button class="maintenant-bouton" onclick={revenirAMaintenant} title="Revenir à maintenant">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="8" />
          <path d="M12 7.5V12l3 2" />
        </svg>
        Maintenant
      </button>

      {#if pisteVisible}
        <div class="legende-frise" aria-hidden="true">
          <span><i style:background={couleurGravite('critique')}></i>Critique</span>
          <span><i style:background={couleurGravite('attention')}></i>Attention</span>
          <span><i style:background={couleurGravite('info')}></i>Info</span>
          {#if couverture}
            <span><i class="large" style:background="var(--historique)"></i>Historique</span>
            <span><i class="large" style:background="var(--previsionnel)"></i>Prévisionnel</span>
          {/if}
        </div>
      {/if}

      <div class="vue-frise">
        {#if pisteVisible}
          <div class="groupe" role="group" aria-label="Zoom de la frise">
            <button
              class="fantome icone"
              onclick={() => zoomer(1 / 1.5)}
              aria-label="Dézoomer la frise"
              title="Dézoomer"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="10.5" cy="10.5" r="6.5"></circle>
                <path d="m15.5 15.5 5 5M7.5 10.5h6"></path>
              </svg>
            </button>
            <button
              class="fantome icone"
              onclick={() => zoomer(1.5)}
              aria-label="Zoomer sur la date choisie"
              title="Zoomer"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="10.5" cy="10.5" r="6.5"></circle>
                <path d="m15.5 15.5 5 5M7.5 10.5h6M10.5 7.5v6"></path>
              </svg>
            </button>
            <button
              class="fantome icone"
              onclick={reinitialiserZoom}
              aria-label="Afficher l'année entière"
              title="Afficher l'année entière"
              disabled={zoomNiveau === ZOOM_MIN}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M3 12h18M3 12l4-4M3 12l4 4M21 12l-4-4M21 12l-4 4" />
              </svg>
            </button>
          </div>
        {/if}
        <button
          class="fantome icone replier"
          onclick={basculerPiste}
          aria-expanded={pisteVisible}
          aria-label={pisteVisible
            ? 'Replier la piste de la frise'
            : 'Déplier la piste de la frise'}
          title={pisteVisible
            ? 'Replier la piste (agrandit la carte)'
            : 'Déplier la piste (repères des contraintes)'}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d={pisteVisible ? 'm6 15 6-6 6 6' : 'm6 9 6 6 6-6'} />
          </svg>
        </button>
      </div>
    </div>

    {#if pisteVisible}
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
        <div class="guide" style:left="{pourcentCurseur}%" aria-hidden="true"></div>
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
          class:visible={lecture}
          class:debut={pourcentCurseur < 12}
          class:fin={pourcentCurseur > 88}
          style:left="{pourcentCurseur}%">{formaterDateHeure(app.instant)}</output
        >
      </div>
    {/if}
  </div>
{/if}

<style>
  .frise {
    display: grid;
    gap: 6px;
    padding: 7px 12px 5px;
  }
  .frise.repliee {
    padding-bottom: 7px;
  }
  .commandes {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 8px;
    align-items: center;
  }
  svg {
    width: 16px;
    height: 16px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .instant-choisi {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .champ-date {
    min-height: 32px;
    font-weight: 650;
    color: var(--titre-panneau);
    font-variant-numeric: tabular-nums;
  }
  .annee,
  .vitesse,
  .maintenant-bouton {
    min-height: 32px;
  }
  .annee {
    font-weight: 700;
    color: var(--titre-panneau);
  }
  .groupe {
    display: flex;
    align-items: center;
    gap: 1px;
    padding: 2px;
    background: var(--plan);
    border: 1px solid var(--bordure);
    border-radius: 10px;
  }
  .groupe button {
    min-height: 26px;
    padding: 3px 8px;
    border-radius: 7px;
    color: var(--encre);
    font-variant-numeric: tabular-nums;
  }
  .groupe button:hover:not(:disabled) {
    background: var(--surface);
    color: var(--accent-texte);
    box-shadow: 0 1px 2px rgb(0 26 112 / 0.1);
  }
  .groupe button.icone {
    width: 28px;
    padding: 0;
  }
  /* Bouton lecture : rond, orange EDF, au centre du lecteur. */
  .lecture {
    width: 32px;
    height: 32px;
    margin: -3px 3px;
    padding: 0;
    border-radius: 50%;
    background: var(--edf-orange);
    border-color: var(--edf-orange);
    color: #ffffff;
    box-shadow: 0 4px 12px -3px rgb(255 94 17 / 0.55);
  }
  .groupe .lecture:hover {
    background: var(--edf-orange-fonce);
    color: #ffffff;
  }
  .lecture svg {
    width: 16px;
    height: 16px;
    fill: currentColor;
    stroke-width: 2.4;
  }
  .lecture.active {
    animation: anneau-lecture 1.6s ease-out infinite;
  }
  @keyframes anneau-lecture {
    0% {
      box-shadow: 0 0 0 0 rgb(255 94 17 / 0.55);
    }
    100% {
      box-shadow: 0 0 0 10px rgb(255 94 17 / 0);
    }
  }
  .maintenant-bouton {
    padding-inline: 10px;
    color: var(--edf-orange-fonce);
    background: var(--edf-orange-pale);
  }
  .maintenant-bouton:hover {
    background: var(--edf-orange);
    color: #ffffff;
  }
  :global(:root[data-theme='sombre']) .maintenant-bouton {
    color: #ffb48a;
  }
  .legende-frise {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 11px;
    margin-left: auto;
    font-size: 11px;
    color: var(--encre-secondaire);
  }
  .legende-frise span {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }
  .legende-frise i {
    width: 14px;
    height: 5px;
    border-radius: 3px;
  }
  .legende-frise i.large {
    height: 8px;
    border: 1px solid var(--bordure-forte);
  }
  .vue-frise {
    display: flex;
    align-items: center;
    gap: 4px;
  }
  .repliee .vue-frise {
    margin-left: auto;
  }
  .replier {
    width: 30px;
    height: 30px;
    padding: 0;
  }
  .pastille.historique {
    background: var(--historique);
    color: var(--accent-texte);
  }
  .pastille.previsionnel {
    background: var(--previsionnel);
    color: var(--comparaison);
  }
  .pastille.non-couverte {
    background: var(--plan);
    color: var(--encre-secondaire);
  }

  /* Piste compacte : graduations, couverture des données, curseur, repères de contraintes. */
  .piste,
  .piste input[type='range'] {
    cursor: ew-resize;
  }
  .piste {
    position: relative;
    margin-inline: 4px;
    touch-action: pan-y;
  }
  .graduations {
    position: absolute;
    inset: 0;
    pointer-events: none;
    z-index: 1;
  }
  .graduation {
    position: absolute;
    top: 12px;
    width: 1px;
    height: 13px;
    background: var(--bordure-forte);
  }
  .graduation span {
    position: absolute;
    top: -13px;
    left: 4px;
    color: var(--encre-secondaire);
    font-size: 10.5px;
    font-weight: 500;
    line-height: 12px;
    white-space: nowrap;
    text-transform: capitalize;
  }
  .graduation.debut span {
    left: 0;
  }
  .graduation.fin span {
    left: 0;
    transform: translateX(-100%);
  }
  .fond {
    position: absolute;
    inset-inline: 0;
    top: 14px;
    height: 8px;
    border-radius: 999px;
    box-shadow: inset 0 1px 2px rgb(0 26 112 / 0.12);
  }
  .plage-source {
    position: absolute;
    top: 15px;
    height: 6px;
    border-radius: 999px;
    z-index: 1;
  }
  .repere {
    position: absolute;
    min-height: 0;
    padding: 0;
    border: none;
    border-radius: 2px;
    opacity: 0.88;
    z-index: 5;
    transition:
      opacity var(--transition),
      transform var(--transition);
  }
  .repere:hover {
    opacity: 1;
    transform: scaleY(1.8);
  }
  /* Maintenant : trait orange EDF, coiffé d'un triangle. */
  .maintenant {
    position: absolute;
    top: 9px;
    bottom: 0;
    width: 2px;
    margin-left: -1px;
    background: var(--edf-orange);
    border-radius: 1px;
    z-index: 3;
    pointer-events: none;
  }
  .maintenant::before {
    content: '';
    position: absolute;
    top: -5px;
    left: -4px;
    border: 5px solid transparent;
    border-top: 5px solid var(--edf-orange);
  }
  /* Guide vertical sous le curseur : montre les repères actifs à l'instant choisi. */
  .guide {
    position: absolute;
    top: 12px;
    bottom: 0;
    width: 2px;
    margin-left: -1px;
    background: var(--accent-hover);
    opacity: 0.35;
    z-index: 2;
    pointer-events: none;
  }
  .curseur {
    position: absolute;
    top: 9px;
    left: 0;
    width: 100%;
    height: 18px;
    min-height: 0;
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
    width: 16px;
    height: 16px;
    margin-top: -5px;
    appearance: none;
    border: 2.5px solid #ffffff;
    border-radius: 50%;
    background: var(--accent-hover);
    box-shadow:
      0 0 0 1px rgb(0 26 112 / 0.25),
      0 2px 6px rgb(0 26 112 / 0.35);
    pointer-events: auto;
    transition: transform var(--transition);
  }
  .curseur:active::-webkit-slider-thumb,
  .curseur:hover::-webkit-slider-thumb {
    transform: scale(1.15);
  }
  .curseur::-moz-range-thumb {
    width: 12px;
    height: 12px;
    border: 2.5px solid #ffffff;
    border-radius: 50%;
    background: var(--accent-hover);
    box-shadow:
      0 0 0 1px rgb(0 26 112 / 0.25),
      0 2px 6px rgb(0 26 112 / 0.35);
    pointer-events: auto;
  }
  .curseur:focus-visible {
    outline: none;
  }
  .curseur:focus-visible::-webkit-slider-thumb {
    box-shadow: 0 0 0 4px rgb(16 87 200 / 0.35);
  }
  /* Bulle de la date courante : au-dessus du curseur, seulement au survol, au clavier ou
     pendant la lecture (la date est déjà dans le champ et sur la carte). */
  .date-courante {
    position: absolute;
    top: -6px;
    z-index: 6;
    display: block;
    width: max-content;
    padding: 1px 8px;
    border-radius: 6px;
    background: var(--accent);
    color: #ffffff;
    font-size: 11px;
    font-weight: 650;
    line-height: 16px;
    white-space: nowrap;
    transform: translateX(-50%);
    pointer-events: none;
    box-shadow: 0 3px 8px -3px rgb(0 26 112 / 0.5);
    opacity: 0;
    transition: opacity var(--transition);
  }
  .piste:hover .date-courante,
  .curseur:focus-visible ~ .date-courante,
  .date-courante.visible {
    opacity: 1;
  }
  .date-courante.debut {
    transform: translateX(-10px);
  }
  .date-courante.fin {
    transform: translateX(calc(-100% + 10px));
  }
  @media (max-width: 1480px) {
    .legende-frise {
      display: none;
    }
    .vue-frise {
      margin-left: auto;
    }
  }
  @media (max-width: 600px) {
    .commandes button,
    .commandes input,
    .commandes select {
      min-height: 36px;
    }
    .groupe button {
      padding: 4px 6px;
    }
  }
</style>
