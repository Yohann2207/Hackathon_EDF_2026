<!--
  Réalimentation automatique : pour un poste hors tension de la situation affichée, cherche
  les chemins qui le remettent sous tension en fermant le moins de lignes possible. Chaque
  proposition indique les lignes à fermer, le nombre de manœuvres, les contraintes à respecter
  et les surcharges éventuelles ; la proposition choisie est tracée sur le schéma (App.svelte).
-->
<script lang="ts">
  import {
    app,
    appliquerProposition,
    chercherRealimentation,
    effacerRealimentation,
  } from '../lib/etat.svelte';
  import type { EtapeChemin } from '../lib/types';
  import ListeContraintes from './ListeContraintes.svelte';

  const config = $derived(app.config);
  const etat = $derived(app.etat);
  const recherche = $derived(app.realimentation);
  const resultat = $derived(recherche.resultat);
  const proposition = $derived(resultat?.propositions[recherche.choix]);

  /** Postes hors tension : ceux de la contrainte topologique « poste hors tension ». */
  const horsTension = $derived(
    (etat?.contraintes ?? [])
      .filter((c) => c.origine === 'topologie' && c.id.startsWith('TOPO-HT-'))
      .flatMap((c) => c.postes),
  );

  const nomPoste = (id: string) => app.reseau?.postes.find((p) => p.id === id)?.nom ?? id;
  const nomLigne = (id: string) => app.reseau?.lignes.find((l) => l.id === id)?.nom ?? id;
  const mw = (valeur: number | null) => (valeur === null ? '?' : `${valeur.toFixed(1)} MW`);

  const LIBELLES_SURCHARGE: Record<EtapeChemin['surcharge'], string> = {
    ok: 'charge acceptable',
    surcharge: 'surcharge',
    inconnue: 'capacité inconnue',
  };

  function resume(manoeuvres: number, km: number): string {
    return `${manoeuvres} manœuvre${manoeuvres > 1 ? 's' : ''} · ${km.toFixed(0)} km`;
  }
</script>

{#if config && etat && horsTension.length > 0}
  <section>
    <h2>Réalimentation</h2>
    <p class="discret">
      Postes hors tension. Cherche les lignes à fermer pour les remettre sous tension.
    </p>
    <ul class="postes">
      {#each horsTension as posteId (posteId)}
        <li>
          <strong>{nomPoste(posteId)}</strong>
          <button
            onclick={() => chercherRealimentation(posteId)}
            disabled={recherche.chargement}
            aria-pressed={recherche.posteId === posteId}
          >
            Trouver un chemin
          </button>
        </li>
      {/each}
    </ul>

    {#if recherche.chargement}
      <p class="discret" role="status">Recherche en cours…</p>
    {:else if recherche.erreur}
      <p class="erreur" role="alert">{recherche.erreur}</p>
    {:else if resultat?.statut === 'aucun_chemin'}
      <p class="erreur">
        Aucun chemin : {nomPoste(resultat.poste_id)} n'est relié à aucun poste alimenté.
      </p>
    {:else if resultat && proposition}
      <div class="resultat" aria-live="polite">
        <h3>Chemin pour {nomPoste(resultat.poste_id)}</h3>

        {#if resultat.propositions.length > 1}
          <div class="choix" role="radiogroup" aria-label="Propositions de chemin">
            {#each resultat.propositions as option, index (option.rang)}
              <button
                role="radio"
                aria-checked={recherche.choix === index}
                class:actif={recherche.choix === index}
                onclick={() => (recherche.choix = index)}
              >
                {index === 0 ? 'Recommandée' : `Variante ${option.rang}`}
                <span class="discret">{resume(option.manoeuvres, option.longueur_km)}</span>
              </button>
            {/each}
          </div>
        {:else}
          <p class="discret">{resume(proposition.manoeuvres, proposition.longueur_km)}</p>
        {/if}

        <p class="parcours">
          {proposition.postes.map(nomPoste).join(' → ')}
        </p>

        <h4>Lignes ({proposition.manoeuvres} à fermer)</h4>
        <ul class="etapes">
          {#each proposition.etapes as etape (etape.ligne_id)}
            <li class:fermer={etape.a_fermer}>
              <div>
                <strong>{nomLigne(etape.ligne_id)}</strong>
                <span class="badge">{etape.a_fermer ? 'À fermer' : 'Déjà en service'}</span>
              </div>
              <div class="discret">
                Charge estimée {mw(etape.charge_estimee_mw)} / capacité {mw(etape.capacite_mw)} ·
                <span class:alerte={etape.surcharge === 'surcharge'}>
                  {etape.surcharge === 'surcharge' ? '⚠ ' : ''}{LIBELLES_SURCHARGE[etape.surcharge]}
                </span>
              </div>
            </li>
          {/each}
        </ul>

        <p>
          Postes réalimentés : <strong
            >{proposition.postes_realimentes.map(nomPoste).join(', ')}</strong
          >
          {#if proposition.charge_reprise_mw !== null}
            ({mw(proposition.charge_reprise_mw)} à reprendre)
          {/if}
        </p>
        {#if proposition.postes_restant_hors_tension.length}
          <p class="erreur">
            Restent hors tension : {proposition.postes_restant_hors_tension
              .map(nomPoste)
              .join(', ')}
          </p>
        {/if}
        {#if proposition.surcharges.length}
          <p class="erreur">
            ⚠ Surcharge estimée sur {proposition.surcharges.map(nomLigne).join(', ')}.
          </p>
        {/if}

        <h4>Contraintes à respecter ({proposition.contraintes.length})</h4>
        <ListeContraintes
          contraintes={proposition.contraintes.map((c) => c.contrainte)}
          {config}
          vide="Aucune contrainte sur ce chemin."
        />
        {#if proposition.contraintes.some((c) => c.nouvelle)}
          <p class="discret">
            Nouvelles après manœuvre :
            {proposition.contraintes
              .filter((c) => c.nouvelle)
              .map((c) => c.contrainte.id)
              .join(', ')}
          </p>
        {/if}

        <div class="actions">
          <button class="principal" onclick={() => appliquerProposition(proposition)}>
            Appliquer dans la simulation
          </button>
          <button onclick={effacerRealimentation}>Fermer</button>
        </div>
      </div>
    {/if}
  </section>
{/if}

<style>
  h2 {
    margin-top: 0;
  }
  h3,
  h4 {
    margin: 10px 0 4px;
  }
  .postes,
  .etapes {
    list-style: none;
    padding: 0;
    margin: 0 0 8px;
    display: grid;
    gap: 4px;
  }
  .postes li,
  .etapes li {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    border: 1px solid var(--bordure);
    border-radius: 6px;
    padding: 4px 8px;
  }
  .etapes li {
    display: block;
  }
  .etapes li.fermer {
    border-color: var(--accent);
    background: var(--accent-clair);
  }
  .badge {
    margin-left: 6px;
    font-size: 0.85em;
    color: var(--accent-texte);
  }
  .choix {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .choix button {
    display: grid;
    text-align: left;
  }
  .choix button.actif {
    border-color: var(--accent);
    background: var(--accent-clair);
  }
  .parcours {
    font-weight: 600;
  }
  .erreur,
  .alerte {
    color: #b3261e;
    font-weight: 600;
  }
  .actions {
    display: flex;
    gap: 6px;
    margin-top: 8px;
  }
</style>
