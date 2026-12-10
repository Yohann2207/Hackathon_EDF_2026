<!--
  Alertes de la situation affichée : contraintes actives, lignes critiques (risques N-1,
  avec le bilan de secours des postes menacés) et postes hors tension.
-->
<script lang="ts">
  import { accesLocal } from '../lib/accesLocal.svelte';
  import { app, basculerLigneSimulee, changerMode } from '../lib/etat.svelte';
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

  function choisirContrainte(contrainte: Contrainte, evenement: MouseEvent) {
    const [type, id] = contrainte.postes.length
      ? (['poste', contrainte.postes[0]] as const)
      : (['ligne', contrainte.lignes[0] ?? contrainte.lignes_declenchantes[0]] as const);
    if (id) app.selection = { type, id, x: evenement.clientX - 360, y: evenement.clientY };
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
    <h2>Contraintes actives ({etat.contraintes.length})</h2>
    <ListeContraintes
      contraintes={etat.contraintes}
      {config}
      vide="Aucune contrainte active dans les données disponibles."
      onchoisir={choisirContrainte}
    />
  </section>

  <section>
    <h2>Risques N-1{etat.analyse_n1_disponible ? ` (${etat.risques_n1.length})` : ''}</h2>
    {#if !etat.analyse_n1_disponible}
      <p class="discret">L’analyse requiert la liste des sources d’alimentation du réseau.</p>
    {:else if etat.risques_n1.length === 0}
      <p class="discret">Aucune ligne dont la perte couperait un poste.</p>
    {:else}
      <p class="discret">Lignes dont la perte couperait l'alimentation de postes :</p>
      <ul class="risques">
        {#each etat.risques_n1 as risque (risque.ligne_id)}
          <li>
            <div>
              <strong>{nomLigne(risque.ligne_id)}</strong> → couperait
              {risque.postes_coupes.map(nomPoste).join(', ')}
              {#each risque.bilans.filter((b) => b.statut !== 'inconnu') as bilan (bilan.poste_id)}
                <div class="discret">{nomPoste(bilan.poste_id)} : {texteBilan(bilan)}</div>
              {/each}
            </div>
            {#if !accesLocal.horsConnexion}
              <button
                onclick={() => simulerPerte(risque.ligne_id)}
                title="Simuler la perte de cette ligne"
              >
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
      <h2>Postes hors tension : secours</h2>
      <ul class="risques">
        {#each etat.secours as bilan (bilan.poste_id)}
          <li>
            <div>
              <strong>{nomPoste(bilan.poste_id)}</strong> : {texteBilan(bilan)}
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
    gap: 8px;
    align-items: start;
    border: 1px solid var(--bordure);
    border-radius: 6px;
    padding: 6px 8px;
  }
</style>
