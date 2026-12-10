<!--
  Choix compact d'un instant (date et heure, au pas d'une heure) avec des raccourcis de
  décalage. Remplace la frise dans les onglets où elle n'est pas affichée (comparaison,
  simulation), pour laisser toute la hauteur à la carte.
-->
<script lang="ts">
  import { lireTexteVocalement } from '../lib/accessibilite.svelte';
  import { decaler, formaterDateHeure } from '../lib/temps';

  interface Props {
    libelle: string;
    /** Instant « AAAA-MM-JJTHH:MM ». */
    valeur: string;
    /** Décalages proposés, en heures (négatif pour reculer). */
    pas?: number[];
    /** Instant de départ des décalages (par défaut : la valeur elle-même). */
    reference?: string;
    /** Repère affiché devant le libellé (« A », « B »), comme sur les cartes côte à côte. */
    repere?: string;
  }

  let {
    libelle,
    valeur = $bindable(),
    pas = [-24, -1, 1, 24],
    reference,
    repere,
  }: Props = $props();

  const id = $props.id();

  /** « +1 h », « −1 j », « +7 j »… */
  function libellePas(heures: number): string {
    const signe = heures < 0 ? '−' : '+';
    const absolu = Math.abs(heures);
    return absolu % 24 === 0 ? `${signe}${absolu / 24} j` : `${signe}${absolu} h`;
  }

  function decalerDe(heures: number) {
    const depart = reference ?? valeur;
    if (depart) valeur = decaler(depart, heures);
  }
</script>

<div class="choix-instant">
  <label for={id}>
    {#if repere}<span class="repere" class:b={repere === 'B'}>{repere}</span>{/if}
    {libelle}
  </label>
  <input
    {id}
    type="datetime-local"
    step="3600"
    bind:value={valeur}
    onchange={() => lireTexteVocalement(`${libelle} : ${formaterDateHeure(valeur)}`)}
  />
  <div class="pas" role="group" aria-label="Décaler : {libelle}">
    {#each pas as heures (heures)}
      <button
        type="button"
        onclick={() => decalerDe(heures)}
        title={reference
          ? `${libellePas(heures)} par rapport à A`
          : `Décaler de ${libellePas(heures)}`}>{libellePas(heures)}</button
      >
    {/each}
  </div>
</div>

<style>
  .choix-instant {
    display: grid;
    gap: 5px;
    margin-bottom: 10px;
  }
  label {
    display: flex;
    align-items: center;
    gap: 7px;
    font-size: 12px;
    font-weight: 650;
    color: var(--texte-libelle);
  }
  .repere {
    display: inline-grid;
    place-items: center;
    width: 20px;
    height: 20px;
    border-radius: 6px;
    background: var(--accent);
    color: #ffffff;
    font-size: 11px;
    font-weight: 800;
  }
  .repere.b {
    background: var(--comparaison);
  }
  input {
    width: 100%;
    min-height: 34px;
    font-weight: 650;
    color: var(--titre-panneau);
    font-variant-numeric: tabular-nums;
  }
  .pas {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .pas button {
    padding: 3px 9px;
    font-size: 12px;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
  }
</style>
