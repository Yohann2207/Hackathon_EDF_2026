<!--
  Système électrique de l'île à l'instant affiché (open data EDF Corse, GET /api/systeme) :
  production par filière (barre empilée + valeurs en clair), part renouvelable, signal
  eCorsicaWatt et bilan de l'année. Indique toujours d'où vient la mesure : temps réel,
  mesure horaire, ou profil de référence quand l'instant n'est pas couvert par l'open data.
-->
<script lang="ts">
  import { preferences } from '../lib/accessibilite.svelte';
  import { app } from '../lib/etat.svelte';
  import { formaterDateHeure } from '../lib/temps';
  import type { ParFiliere } from '../lib/types';

  /** Couleurs « statut » du signal eCorsicaWatt (icône + libellé, jamais la couleur seule). */
  const SIGNAL: Record<string, { couleur: string; icone: string }> = {
    vert: { couleur: '#0aac23', icone: '●' },
    orange: { couleur: '#fbb315', icone: '▲' },
    rouge: { couleur: '#dc3c3d', icone: '■' },
  };

  const systeme = $derived(app.systeme);
  const production = $derived(systeme?.production ?? null);

  const sourceTexte = $derived.by(() => {
    if (!production) return '';
    const date = formaterDateHeure(production.date_mesure);
    switch (production.source) {
      case 'temps_reel':
        return `Mesure en temps réel du ${date}`;
      case 'mesure_horaire':
        return `Mesure horaire du ${date}`;
      default:
        return `Profil de référence : même jour et même heure en ${production.date_mesure.slice(0, 4)} (instant non couvert par l'open data)`;
    }
  });

  function couleur(filiere: ParFiliere): string {
    return (preferences.theme === 'sombre' && filiere.couleur_sombre) || filiere.couleur;
  }

  function nombre(valeur: number, decimales = 0): string {
    return valeur.toLocaleString('fr-FR', {
      minimumFractionDigits: decimales,
      maximumFractionDigits: decimales,
    });
  }
</script>

{#if systeme && (production || systeme.ecorsicawatt || systeme.annuel)}
  <section aria-labelledby="titre-systeme">
    <h2 id="titre-systeme">Système électrique de l'île</h2>

    {#if production}
      <p class="discret">{sourceTexte}</p>
      <p class="chiffres">
        <span><strong>{nombre(production.total_mw)} MW</strong> produits ou importés</span>
        {#if production.part_enr !== null}
          <span><strong>{nombre(production.part_enr, 1)} %</strong> renouvelable</span>
        {/if}
        {#if production.cout_eur_mwh !== null}
          <span><strong>{nombre(production.cout_eur_mwh)} €/MWh</strong> coût moyen</span>
        {/if}
      </p>
      <div class="barre" role="img" aria-label="Répartition de la production par filière">
        {#each production.filieres as filiere (filiere.filiere)}
          <span
            style:flex-grow={filiere.mw}
            style:background={couleur(filiere)}
            title="{filiere.libelle} : {nombre(filiere.mw)} MW ({nombre(filiere.part, 1)} %)"
          ></span>
        {/each}
      </div>
      <ul class="legende">
        {#each production.filieres as filiere (filiere.filiere)}
          <li>
            <span class="pastille" style:background={couleur(filiere)} aria-hidden="true"></span>
            <span class="libelle">{filiere.libelle}</span>
            <span class="valeur">{nombre(filiere.mw)} MW</span>
            <span class="valeur discret">{nombre(filiere.part, 1)} %</span>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="discret">Aucune mesure de production pour cet instant.</p>
    {/if}

    {#if systeme.ecorsicawatt}
      {@const signal = SIGNAL[systeme.ecorsicawatt.couleur]}
      <p class="signal">
        <span aria-hidden="true" style:color={signal?.couleur}>{signal?.icone ?? '●'}</span>
        eCorsicaWatt : <strong>{systeme.ecorsicawatt.texte}</strong>
        {#if systeme.ecorsicawatt.etat_recharge}
          <span class="discret">— recharge {systeme.ecorsicawatt.etat_recharge.toLowerCase()}</span>
        {/if}
      </p>
    {/if}

    {#if systeme.annuel}
      <p class="discret">
        En {systeme.annuel.annee} : {nombre(systeme.annuel.total_gwh)} GWh{#if systeme.annuel.part_enr !== null},
          {nombre(systeme.annuel.part_enr, 1)} % renouvelable{/if}{#if systeme.annuel.co2_kt !== null},
          {nombre(systeme.annuel.co2_kt)} kt de CO₂{/if}.
      </p>
    {/if}
    <p class="attribution">{systeme.attribution}</p>
  </section>
{/if}

<style>
  h2 {
    margin: 12px 0 4px;
  }
  p {
    margin: 4px 0;
    font-size: 13px;
  }
  .chiffres {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 12px;
  }
  .barre {
    display: flex;
    gap: 2px;
    height: 14px;
    margin: 6px 0;
  }
  .barre span {
    min-width: 2px;
  }
  .barre span:first-child {
    border-radius: 4px 0 0 4px;
  }
  .barre span:last-child {
    border-radius: 0 4px 4px 0;
  }
  .legende {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 2px;
    font-size: 13px;
  }
  .legende li {
    display: grid;
    grid-template-columns: 12px 1fr auto 52px;
    align-items: center;
    gap: 6px;
  }
  .pastille {
    width: 10px;
    height: 10px;
    border-radius: 2px;
  }
  .valeur {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .signal {
    margin-top: 8px;
  }
  .attribution {
    font-size: 11px;
    color: var(--encre-secondaire);
  }
</style>
