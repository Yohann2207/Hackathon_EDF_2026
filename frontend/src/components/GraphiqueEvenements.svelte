<script lang="ts">
  import type { CategorieEvenement, EvenementVisualisation } from '../lib/types';
  import {
    CATEGORIES_EVENEMENTS,
    JOUR_MS,
    dateCourte,
    evenementActif,
    positionTemporelle,
    tempsCivil,
  } from '../lib/visualisation';

  interface Props {
    debut: number;
    fin: number;
    instant: number;
    evenements: EvenementVisualisation[];
    choisirInstant: (instant: number) => void;
  }

  let { debut, fin, instant, evenements, choisirInstant }: Props = $props();
  const categories = Object.keys(CATEGORIES_EVENEMENTS) as CategorieEvenement[];

  const groupes = $derived.by(() => {
    const nbJours = Math.round((fin - debut) / JOUR_MS);
    const pas = Math.ceil(nbJours / 28) * JOUR_MS;
    const groupes = Array.from({ length: Math.ceil((fin - debut) / pas) }, (_, index) => {
      const ouverture = debut + index * pas;
      return {
        ouverture,
        fermeture: Math.min(ouverture + pas, fin),
        compte: { consignation: 0, indisponibilite: 0, etat_special: 0 },
        total: 0,
        premierEvenement: null as number | null,
      };
    });
    for (const evenement of evenements) {
      const ouverture = tempsCivil(evenement.debut);
      if (ouverture < debut || ouverture >= fin) continue;
      const groupe = groupes[Math.floor((ouverture - debut) / pas)];
      groupe.compte[evenement.categorie]++;
      groupe.total++;
      groupe.premierEvenement = Math.min(groupe.premierEvenement ?? ouverture, ouverture);
    }
    return groupes;
  });
  const pic = $derived(Math.max(0, ...groupes.map(({ total }) => total)));
  const visibles = $derived(
    categories.filter((categorie) => groupes.some((groupe) => groupe.compte[categorie] > 0)),
  );
  const position = $derived(positionTemporelle(instant, { debut, fin }) * 100);
  const groupeSelectionne = $derived(
    groupes.find((groupe) => groupe.ouverture <= instant && instant < groupe.fermeture),
  );
  const actifs = $derived(evenements.filter((evenement) => evenementActif(evenement, instant)));
  const consignationsActives = $derived(
    actifs.filter((evenement) => evenement.categorie === 'consignation').length,
  );

  function intervalleLisible(groupe: (typeof groupes)[number]): string {
    const premier = dateCourte.format(groupe.ouverture);
    const dernier = dateCourte.format(groupe.fermeture - JOUR_MS);
    return premier === dernier ? premier : `${premier} – ${dernier}`;
  }

  function decrire(groupe: (typeof groupes)[number]): string {
    const comptes = visibles
      .filter((categorie) => groupe.compte[categorie])
      .map(
        (categorie) => `${CATEGORIES_EVENEMENTS[categorie].libelle} ${groupe.compte[categorie]}`,
      );
    return `${intervalleLisible(groupe)} · ${comptes.join(', ') || 'Aucun début d’événement'}`;
  }
</script>

<div class="resume">
  <h4>Débuts d’événements</h4>
  {#if groupeSelectionne}
    <span class="discret">
      {intervalleLisible(groupeSelectionne)} · {groupeSelectionne.total}
      {groupeSelectionne.total === 1 ? 'début' : 'débuts'}
    </span>
  {/if}
  <output>
    <strong>{actifs.length}</strong>
    {actifs.length === 1 ? 'événement actif' : 'événements actifs'}
    {#if consignationsActives}
      <span class="discret">
        dont {consignationsActives}
        {consignationsActives === 1 ? 'consignation' : 'consignations'}
      </span>
    {/if}
  </output>
</div>
{#if groupes.length}
  <div class="graphique">
    <span class="repere-pic discret" aria-hidden="true">{pic}</span>
    <div class="barres" aria-label="Débuts des événements sur la période">
      {#each groupes as groupe (groupe.ouverture)}
        <button
          type="button"
          class="colonne"
          class:colonne-active={groupe === groupeSelectionne}
          style:flex-grow={(groupe.fermeture - groupe.ouverture) / JOUR_MS}
          aria-label={decrire(groupe)}
          aria-pressed={groupe === groupeSelectionne}
          title={decrire(groupe)}
          onclick={() => choisirInstant(groupe.premierEvenement ?? groupe.ouverture)}
        >
          <span class="pile" style:height="{(groupe.total / (pic || 1)) * 100}%">
            {#each visibles as categorie (categorie)}
              <span
                style:background={CATEGORIES_EVENEMENTS[categorie].couleur}
                style:flex-grow={groupe.compte[categorie]}
              ></span>
            {/each}
          </span>
        </button>
      {/each}
      <span class="curseur" style:left="{position}%" aria-hidden="true"></span>
    </div>
    <div class="dates discret">
      <span>{dateCourte.format(debut)}</span>
      {#if fin - debut > JOUR_MS}
        <span>{dateCourte.format(fin - JOUR_MS)}</span>
      {/if}
    </div>
  </div>
  {#if visibles.length}
    <div class="legende discret">
      {#each visibles as categorie (categorie)}
        <span>
          <i style:background={CATEGORIES_EVENEMENTS[categorie].couleur} aria-hidden="true"></i>
          {CATEGORIES_EVENEMENTS[categorie].libelle}
        </span>
      {/each}
    </div>
  {/if}
{/if}

<style>
  .resume {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 4px 10px;
    margin-bottom: 4px;
  }
  h4 {
    margin: 0;
    font-size: 13px;
    color: var(--texte-titre-secondaire);
  }
  output {
    margin-left: auto;
    color: var(--texte-valeur);
    font-size: 13px;
  }
  output span {
    margin-left: 4px;
  }
  .graphique {
    display: grid;
    grid-template-columns: var(--largeur-graduations, 3.2rem) minmax(0, 1fr);
    gap: 2px 6px;
    align-items: start;
  }
  .repere-pic {
    line-height: 1;
    text-align: right;
  }
  .barres {
    position: relative;
    display: flex;
    height: 82px;
    border-block: 1px solid var(--bordure);
    background: linear-gradient(transparent 49%, var(--bordure) 50%, transparent 51%);
  }
  .colonne {
    display: flex;
    flex-basis: 0;
    align-items: end;
    justify-content: center;
    min-width: 0;
    padding: 0;
    border: 0;
    border-radius: 0;
    background: transparent;
  }
  .colonne:hover,
  .colonne-active {
    background: var(--accent-clair);
  }
  .pile {
    display: flex;
    flex-direction: column-reverse;
    width: min(68%, 34px);
    overflow: hidden;
    border-radius: 3px 3px 0 0;
  }
  .curseur {
    position: absolute;
    inset-block: -3px;
    width: 2px;
    background: var(--accent);
    pointer-events: none;
  }
  .dates {
    display: flex;
    grid-column: 2;
    justify-content: space-between;
  }
  .legende {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 16px;
    margin: 6px 0 0 calc(var(--largeur-graduations, 3.2rem) + 6px);
  }
  .legende span {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }
  .legende i {
    width: 8px;
    height: 8px;
    border-radius: 2px;
  }
</style>
