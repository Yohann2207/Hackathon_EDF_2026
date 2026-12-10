<!--
  Frise temporelle : choix de la date et de l'heure, pas de ±1 h / ±1 jour, saut au
  changement précédent ou suivant, curseur sur toute la période couverte par les données.
  Le repère « maintenant » sépare l'historique (à gauche) du prévisionnel (à droite) ;
  les travaux et états spéciaux apparaissent comme des repères cliquables.
-->
<script lang="ts">
  import { app, deplacer, revenirAMaintenant } from '../lib/etat.svelte';
  import {
    decaler,
    ecartHeures,
    formaterDateHeure,
    formaterPeriode,
    heurePleine,
  } from '../lib/temps';

  const config = $derived(app.config);

  /** Bornes de la frise : données disponibles, « maintenant » et instant affiché, plus un jour de marge. */
  const bornes = $derived.by(() => {
    if (!config || !app.instant) return null;
    const dates = [
      config.periodes.debut,
      config.periodes.fin,
      config.transits.debut,
      config.transits.fin,
      config.maintenant,
      app.instant,
    ]
      .filter((d): d is string => Boolean(d))
      .map((d) => d.slice(0, 16));
    const debut = dates.reduce((a, b) => (a < b ? a : b));
    const fin = dates.reduce((a, b) => (a > b ? a : b));
    return { debut: decaler(heurePleine(debut), -24), fin: decaler(heurePleine(fin), 24) };
  });
  const totalHeures = $derived(bornes ? Math.max(1, ecartHeures(bornes.debut, bornes.fin)) : 1);
  const positionHeures = $derived(bornes ? ecartHeures(bornes.debut, app.instant) : 0);
  const pourcentMaintenant = $derived(
    bornes && config ? (ecartHeures(bornes.debut, config.maintenant) / totalHeures) * 100 : 0,
  );
  const reperes = $derived.by(() => {
    if (!bornes || !config) return [];
    return app.evenements.map((e) => {
      const debut = Math.max(0, ecartHeures(bornes.debut, e.debut));
      const fin = e.fin ? ecartHeures(bornes.debut, e.fin) : debut + 1;
      return {
        cle: `${e.ligne_id}-${e.debut}-${e.source}`,
        gauche: (debut / totalHeures) * 100,
        largeur: Math.max(0.25, ((fin - debut) / totalHeures) * 100),
        couleur: config.etats[e.etat]?.style.couleur ?? '#888888',
        titre: `${e.ligne_id} — ${config.etats[e.etat]?.libelle ?? e.etat} ${formaterPeriode(e.debut, e.fin)}${e.annotation ? ` : ${e.annotation}` : ''}`,
        debut: e.debut.slice(0, 16),
      };
    });
  });

  function surCurseur(evenement: Event) {
    if (!bornes) return;
    const heures = Number((evenement.currentTarget as HTMLInputElement).value);
    app.instant = decaler(bornes.debut, heures);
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
      <input
        type="datetime-local"
        bind:value={app.instant}
        step="3600"
        aria-label="Date et heure observées"
      />
      <button onclick={() => changementVoisin(-1)} title="Changement précédent">⏮</button>
      <button onclick={() => deplacer(-24)} title="Reculer d'un jour">−1 j</button>
      <button onclick={() => deplacer(-1)} title="Reculer d'une heure">−1 h</button>
      <button onclick={revenirAMaintenant} title="Revenir à maintenant">Maintenant</button>
      <button onclick={() => deplacer(1)} title="Avancer d'une heure">+1 h</button>
      <button onclick={() => deplacer(24)} title="Avancer d'un jour">+1 j</button>
      <button onclick={() => changementVoisin(1)} title="Changement suivant">⏭</button>
      <span class="instant">{formaterDateHeure(app.instant)}</span>
      {#if app.etat}
        <span class="pastille {app.etat.temporalite}">
          {app.etat.temporalite === 'historique' ? 'Historique' : 'Prévisionnel'}
        </span>
      {/if}
    </div>

    <div class="piste">
      <div
        class="fond"
        style="background: linear-gradient(to right, var(--historique) {pourcentMaintenant}%, var(--previsionnel) {pourcentMaintenant}%)"
      ></div>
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
      <div class="maintenant" style:left="{pourcentMaintenant}%" title="Maintenant">
        <span>maintenant</span>
      </div>
      <input
        class="curseur"
        type="range"
        min="0"
        max={Math.round(totalHeures)}
        step="1"
        value={Math.round(positionHeures)}
        oninput={surCurseur}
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
  .pastille.historique {
    background: var(--historique);
  }
  .pastille.previsionnel {
    background: var(--previsionnel);
    color: var(--comparaison);
  }
  .piste {
    position: relative;
    height: 30px;
  }
  .fond {
    position: absolute;
    inset: 9px 0;
    border-radius: 6px;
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
</style>
