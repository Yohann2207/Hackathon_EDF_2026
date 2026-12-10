<!--
  Alertes de la situation affichée : contraintes actives, lignes critiques (risques N-1,
  avec le bilan de secours des postes menacés) et postes hors tension.
-->
<script lang="ts">
  import { accesLocal } from '../lib/accesLocal.svelte';
  import { app, basculerLigneSimulee, changerMode, montrerSurCarte } from '../lib/etat.svelte';
  import type { BilanSecours, Contrainte } from '../lib/types';
  import ListeContraintes from './ListeContraintes.svelte';

  const config = $derived(app.config);
  const etat = $derived(app.etat);
  const nomPoste = (id: string) => app.reseau?.postes.find((p) => p.id === id)?.nom ?? id;
  const nomLigne = (id: string) => app.reseau?.lignes.find((l) => l.id === id)?.nom ?? id;

  const LIBELLES_SECOURS: Record<BilanSecours['statut'], string> = {
    couvert: 'secours suffisant',
    partiel: 'secours partiel',
    aucun: 'aucun secours',
    inconnu: 'secours non évalué',
  };

  /** Recentre la carte sur l'ouvrage et ouvre sa fenêtre au centre de la carte. */
  function voirSurCarte(type: 'ligne' | 'poste', id: string) {
    const carte = document.querySelector('main.centre')?.getBoundingClientRect();
    const x = carte ? carte.left + carte.width / 2 : window.innerWidth / 2;
    const y = carte ? carte.top + carte.height / 2 : window.innerHeight / 2;
    montrerSurCarte(type, id, x, y);
  }

  function choisirContrainte(contrainte: Contrainte) {
    const [type, id] = contrainte.postes.length
      ? (['poste', contrainte.postes[0]] as const)
      : (['ligne', contrainte.lignes[0] ?? contrainte.lignes_declenchantes[0]] as const);
    if (id) voirSurCarte(type, id);
  }

  function simulerPerte(ligneId: string) {
    if (app.mode !== 'simulation') changerMode('simulation');
    basculerLigneSimulee(ligneId);
  }

  function texteBilan(bilan: BilanSecours): string {
    const libelle = LIBELLES_SECOURS[bilan.statut];
    return bilan.deficit_mw ? `${libelle}, déficit ${bilan.deficit_mw.toFixed(1)} MW` : libelle;
  }
</script>

{#if etat?.temporalite === null}
  <section>
    <h2>État du réseau</h2>
    <p class="discret">Le classeur ne contient aucun état horaire pour cette date.</p>
  </section>
{:else if config && etat}
  <section>
    <h2>
      Contraintes actives
      <span class="compteur" class:alerte={etat.contraintes.length > 0}
        >{etat.contraintes.length}</span
      >
    </h2>
    <ListeContraintes
      contraintes={etat.contraintes}
      {config}
      vide="Aucune contrainte active dans les données disponibles."
      onchoisir={choisirContrainte}
    />
  </section>

  <section>
    <h2>
      Risques N-1
      {#if etat.analyse_n1_disponible}
        <span class="compteur" class:alerte={etat.risques_n1.length > 0}
          >{etat.risques_n1.length}</span
        >
      {/if}
    </h2>
    {#if !etat.analyse_n1_disponible}
      <p class="discret">L’analyse requiert la liste des sources d’alimentation du réseau.</p>
    {:else if etat.risques_n1.length === 0}
      <p class="discret">Aucune ligne dont la perte couperait un poste.</p>
    {:else}
      <p class="discret">Lignes dont la perte couperait l'alimentation de postes :</p>
      <ul class="risques">
        {#each etat.risques_n1 as risque (risque.ligne_id)}
          <li class="risque">
            <div class="texte">
              <button
                class="lien"
                onclick={() => voirSurCarte('ligne', risque.ligne_id)}
                title="Voir cette ligne sur la carte">{nomLigne(risque.ligne_id)}</button
              >
              <span>couperait {risque.postes_coupes.map(nomPoste).join(', ')}</span>
              {#each risque.bilans.filter((b) => b.statut !== 'inconnu') as bilan (bilan.poste_id)}
                <span class="discret bilan statut-{bilan.statut}">
                  {nomPoste(bilan.poste_id)} : {texteBilan(bilan)}
                </span>
              {/each}
            </div>
            {#if !accesLocal.horsConnexion}
              <button
                class="simuler"
                onclick={() => simulerPerte(risque.ligne_id)}
                title="Simuler la perte de cette ligne"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="6" cy="6" r="3" />
                  <circle cx="6" cy="18" r="3" />
                  <path d="M8.1 8.1 20 20M8.1 15.9 20 4" />
                </svg>
                Simuler
              </button>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
  </section>

  {#if etat.secours.length}
    <section>
      <h2>
        Postes hors tension : secours
        <span class="compteur alerte">{etat.secours.length}</span>
      </h2>
      <ul class="risques">
        {#each etat.secours as bilan (bilan.poste_id)}
          <li class="hors-tension">
            <div class="texte">
              <button
                class="lien"
                onclick={() => voirSurCarte('poste', bilan.poste_id)}
                title="Voir ce poste sur la carte">{nomPoste(bilan.poste_id)}</button
              >
              <span>{texteBilan(bilan)}</span>
              {#if bilan.consommation_mw !== null && bilan.reprise_mw !== null}
                <div class="discret">
                  {bilan.consommation_mw.toFixed(1)} MW à reprendre, {bilan.reprise_mw.toFixed(1)} MW
                  de reprise possible
                </div>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
    </section>
  {/if}
{/if}

<style>
  section:first-child h2 {
    margin-top: 0;
  }
  .risques {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 6px;
  }
  .risques li {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    align-items: center;
    padding: 9px 10px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-left: 3px solid #fbb315;
    border-radius: var(--rayon-moyen);
    transition:
      box-shadow var(--transition),
      border-color var(--transition);
  }
  .risques li:hover {
    border-color: var(--bordure-forte);
    border-left-color: #fbb315;
    box-shadow: var(--ombre-douce);
  }
  .risques li.hors-tension {
    border-left-color: #dc3c3d;
  }
  .texte {
    display: grid;
    gap: 2px;
    min-width: 0;
    font-size: 13px;
  }
  /* Nom d'ouvrage : lien qui recentre la carte. */
  .lien {
    justify-self: start;
    padding: 0;
    border: 0;
    background: none;
    color: var(--titre-panneau);
    font-weight: 700;
    text-align: left;
    text-decoration: underline;
    text-decoration-color: transparent;
    text-underline-offset: 3px;
  }
  .lien:hover {
    background: none;
    color: var(--accent-hover);
    text-decoration-color: currentColor;
  }
  .bilan.statut-aucun,
  .bilan.statut-partiel {
    color: var(--edf-orange-fonce);
  }
  :global(:root[data-theme='sombre']) .bilan.statut-aucun,
  :global(:root[data-theme='sombre']) .bilan.statut-partiel {
    color: #ff9a5c;
  }
  .simuler {
    flex: 0 0 auto;
    padding: 5px 10px;
    font-size: 12px;
  }
  .simuler svg {
    width: 14px;
    height: 14px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
</style>
