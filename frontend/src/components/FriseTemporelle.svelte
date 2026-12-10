<!--
  Frise temporelle : choix de la date et de l'heure, pas de ±1 h / ±1 jour, saut au
  changement précédent ou suivant, curseur limité à l'année sélectionnée.
  Le repère « maintenant » sépare l'historique (à gauche) du prévisionnel (à droite) ;
  les travaux et états spéciaux apparaissent comme des repères cliquables.
-->
<script lang="ts">
  import { lireTexteVocalement, preferences } from '../lib/accessibilite.svelte';
  import { accesLocal } from '../lib/accesLocal.svelte';
  import { styleEtat } from '../lib/couleurs';
  import { app, deplacer, revenirAMaintenant } from '../lib/etat.svelte';
  import { decaler, ecartHeures, formaterDateHeure, formaterPeriode } from '../lib/temps';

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
  const historique = $derived(couverture?.historique?.at(-1));
  const previsionnel = $derived(couverture?.previsionnel?.[0]);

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
  const positionHeures = $derived(
    bornes ? Math.min(derniereHeure, Math.max(0, ecartHeures(bornes.debut, app.instant))) : 0,
  );
  const maintenantDansAnnee = $derived(
    bornes && config
      ? bornes.debut <= config.maintenant.slice(0, 16) &&
          config.maintenant.slice(0, 16) < bornes.fin
      : false,
  );
  const pourcentMaintenant = $derived(
    bornes && config && maintenantDansAnnee
      ? (ecartHeures(bornes.debut, config.maintenant) / totalHeures) * 100
      : 0,
  );
  const reperes = $derived.by(() => {
    if (!bornes || !config) return [];
    return app.evenements.flatMap((e) => {
      const debutEvenement = e.debut.slice(0, 16);
      const finEvenement = (e.fin ?? decaler(debutEvenement, 1)).slice(0, 16);
      if (debutEvenement >= bornes.fin || finEvenement <= bornes.debut) return [];
      const debutVisible = debutEvenement < bornes.debut ? bornes.debut : debutEvenement;
      const finVisible = finEvenement > bornes.fin ? bornes.fin : finEvenement;
      const gauche = (ecartHeures(bornes.debut, debutVisible) / totalHeures) * 100;
      return [
        {
          cle: `${e.ligne_id}-${e.debut}-${e.source}`,
          gauche,
          largeur: Math.min(
            100 - gauche,
            Math.max(0.25, (ecartHeures(debutVisible, finVisible) / totalHeures) * 100),
          ),
          couleur: styleEtat(config, e.etat, preferences.filtreDaltonisme).couleur,
          titre: `${e.ligne_id} — ${config.etats[e.etat]?.libelle ?? e.etat} ${formaterPeriode(e.debut, e.fin)}${e.annotation ? ` : ${e.annotation}` : ''}`,
          debut: debutVisible,
        },
      ];
    });
  });
  const plagesSource = $derived.by(() => {
    if (!bornes || !couverture) return [];
    return Object.entries(couverture).flatMap(([source, plages]) =>
      plages.flatMap((plage) => {
        if (plage.debut >= bornes.fin || plage.fin <= bornes.debut) return [];
        const debut = plage.debut < bornes.debut ? bornes.debut : plage.debut;
        const fin = plage.fin > bornes.fin ? bornes.fin : plage.fin;
        return [
          {
            cle: `${source}-${plage.debut}`,
            gauche: (ecartHeures(bornes.debut, debut) / totalHeures) * 100,
            largeur: (ecartHeures(debut, fin) / totalHeures) * 100,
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
      <input
        type="datetime-local"
        bind:value={app.instant}
        step="3600"
        aria-label="Date et heure observées"
        onchange={annoncerDateChoisie}
      />
      <button onclick={() => changementVoisin(-1)} title="Changement précédent">⏮</button>
      <button onclick={() => deplacer(-24)} title="Reculer d'un jour">−1 j</button>
      <button onclick={() => deplacer(-1)} title="Reculer d'une heure">−1 h</button>
      <button onclick={revenirAMaintenant} title="Revenir à maintenant">Maintenant</button>
      <button onclick={() => deplacer(1)} title="Avancer d'une heure">+1 h</button>
      <button onclick={() => deplacer(24)} title="Avancer d'un jour">+1 j</button>
      <button onclick={() => changementVoisin(1)} title="Changement suivant">⏭</button>
      {#if historique}
        <button onclick={() => (app.instant = decaler(historique.fin, -1))}>
          Historique {decaler(historique.fin, -1).slice(0, 4)}
        </button>
      {/if}
      {#if previsionnel}
        <button onclick={() => (app.instant = previsionnel.debut.slice(0, 16))}>
          Prévisions {previsionnel.debut.slice(0, 4)}
        </button>
      {/if}
      <span class="instant">{formaterDateHeure(app.instant)}</span>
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

    <div class="piste">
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
          style:background={repere.couleur}
          title={repere.titre}
          aria-label={repere.titre}
          onclick={() => (app.instant = repere.debut)}
        ></button>
      {/each}
      {#if maintenantDansAnnee}
        <div class="maintenant" style:left="{pourcentMaintenant}%" title="Maintenant">
          <span>maintenant</span>
        </div>
      {/if}
      <input
        class="curseur"
        type="range"
        min="0"
        max={derniereHeure}
        step="1"
        value={Math.round(positionHeures)}
        oninput={surCurseur}
        onchange={annoncerDateChoisie}
        aria-label="Position dans le temps"
      />
    </div>
    <div class="legende-frise discret">
      <span>◀ Historique</span>
      <span>Prévisionnel ▶</span>
    </div>
  </div>
{/if}

<style>
  .frise {
    display: grid;
    gap: 8px;
  }
  .commandes {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
  }
  .instant {
    font-weight: 600;
    margin-left: 8px;
  }
  .selection-annee {
    display: flex;
    align-items: center;
    gap: 4px;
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
  .piste {
    position: relative;
    height: 30px;
  }
  .fond,
  .plage-source {
    position: absolute;
    inset-block: 9px;
    border-radius: 6px;
  }
  .fond {
    inset-inline: 0;
  }
  .repere {
    position: absolute;
    top: 6px;
    height: 18px;
    padding: 0;
    border: none;
    border-radius: 2px;
    opacity: 0.85;
    z-index: 1;
  }
  .maintenant {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 2px;
    background: var(--encre);
    z-index: 2;
    pointer-events: none;
  }
  .maintenant span {
    position: absolute;
    top: -14px;
    left: 4px;
    font-size: 10px;
    white-space: nowrap;
  }
  .curseur {
    position: absolute;
    inset: 0;
    width: 100%;
    margin: 0;
    background: transparent;
    z-index: 3;
    pointer-events: none;
  }
  .curseur::-webkit-slider-thumb {
    pointer-events: auto;
  }
  .curseur::-moz-range-thumb {
    pointer-events: auto;
  }
  .legende-frise {
    display: flex;
    justify-content: space-between;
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
    .maintenant span {
      display: none;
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
