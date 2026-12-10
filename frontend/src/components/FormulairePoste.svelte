<!--
  Formulaire de pose (ou de modification) d'un poste en simulation : nom, type, tension,
  consommation de référence et capacité de reprise du secours par saison. Ces valeurs
  alimentent la simulation comme pour un poste réel (bilan de secours, risques N-1).
  Types et tensions proposés viennent de la configuration (GET /api/config).
-->
<script lang="ts">
  import {
    app,
    fermerFormulairePoste,
    scenarioCourant,
    validerFormulairePoste,
  } from '../lib/etat.svelte';
  import { consommationMoyenneMw, detailsParDefaut } from '../lib/scenario';
  import type { Saison } from '../lib/types';

  const SAISONS: { id: Saison; libelle: string }[] = [
    { id: 'hiver', libelle: 'Hiver' },
    { id: 'ete', libelle: 'Été' },
  ];

  let dialogue: HTMLDialogElement | undefined = $state();

  const formulaire = $derived(app.simulation.formulairePoste);
  const config = $derived(app.config);
  const emplacement = $derived(
    app.reseauBase?.emplacements.find((e) => e.id === formulaire?.emplacementId),
  );
  const posteEdite = $derived(
    formulaire?.posteId
      ? scenarioCourant().postesAjoutes.find((p) => p.id === formulaire.posteId)
      : undefined,
  );

  // Champs du formulaire ; un nombre vide (null) signifie « non renseigné ».
  let nom = $state('');
  let type = $state('');
  let tension = $state('');
  let consommation = $state<number | null>(null);
  let reprise = $state<Record<Saison, number | null>>({ hiver: null, ete: null });

  /** Pré-remplit les champs à chaque ouverture (valeurs du poste édité, ou par défaut). */
  $effect(() => {
    if (!formulaire || !emplacement || !config) {
      if (dialogue?.open) dialogue.close();
      return;
    }
    const depart = posteEdite ?? detailsParDefaut(emplacement, config);
    nom = depart.nom || emplacement.nom;
    type = depart.type;
    tension = String(depart.tension_kv);
    consommation = depart.consommation_mw ?? null;
    reprise = { hiver: depart.reprise_mw?.hiver ?? null, ete: depart.reprise_mw?.ete ?? null };
    if (dialogue && !dialogue.open) dialogue.showModal();
  });

  /** Valeur d'un champ numérique : null s'il est vide ou invalide. */
  function nombre(valeur: number | null | undefined): number | null {
    return typeof valeur === 'number' && Number.isFinite(valeur) ? valeur : null;
  }

  function valider(evenement: SubmitEvent) {
    evenement.preventDefault();
    const reprises: Partial<Record<Saison, number>> = {};
    for (const { id } of SAISONS) {
      const valeur = nombre(reprise[id]);
      if (valeur !== null) reprises[id] = valeur;
    }
    validerFormulairePoste({
      nom: nom.trim() || null,
      type,
      tension_kv: Number(tension),
      consommation_mw: nombre(consommation),
      reprise_mw: reprises,
    });
    if (!app.simulation.formulairePoste) dialogue?.close();
  }

  function fermer() {
    dialogue?.close();
    fermerFormulairePoste();
  }
</script>

<dialog
  bind:this={dialogue}
  onclose={fermerFormulairePoste}
  aria-labelledby="titre-formulaire-poste"
>
  {#if formulaire && emplacement && config}
    <form onsubmit={valider}>
      <h2 id="titre-formulaire-poste">
        {posteEdite ? 'Modifier le poste' : 'Nouveau poste'} — {emplacement.nom}
      </h2>
      {#if emplacement.population !== null}
        <p class="discret">
          Commune de {emplacement.population.toLocaleString('fr-FR')} habitants.
        </p>
      {/if}
      {#if emplacement.consommation_mwh_an != null}
        <p class="discret">
          Consommation de la commune en {emplacement.annee_consommation} :
          {emplacement.consommation_mwh_an.toLocaleString('fr-FR')} MWh, soit
          {consommationMoyenneMw(emplacement)?.toLocaleString('fr-FR')} MW en moyenne (open data EDF Corse)
          — valeur proposée ci-dessous.
        </p>
      {/if}

      <label>
        Nom
        <input type="text" bind:value={nom} maxlength="80" required />
      </label>
      <div class="ligne">
        <label>
          Type
          <select bind:value={type}>
            {#each Object.entries(config.types_postes) as [id, t] (id)}
              <option value={id}>{t.libelle}{t.est_source ? ' (source)' : ''}</option>
            {/each}
          </select>
        </label>
        <label>
          Tension
          <select bind:value={tension}>
            {#each Object.entries(config.niveaux_tension) as [kv, niveau] (kv)}
              <option value={kv}>{niveau.libelle}</option>
            {/each}
          </select>
        </label>
      </div>

      <fieldset>
        <legend>Consommation et secours</legend>
        <label>
          Consommation de référence (MW)
          <input
            type="number"
            min="0"
            step="0.1"
            bind:value={consommation}
            placeholder="Non renseignée"
          />
        </label>
        <div class="ligne">
          {#each SAISONS as saison (saison.id)}
            <label>
              Reprise du secours, {saison.libelle.toLowerCase()} (MW)
              <input
                type="number"
                min="0"
                step="0.1"
                bind:value={reprise[saison.id]}
                placeholder="Non renseignée"
              />
            </label>
          {/each}
        </div>
        <p class="discret">
          Si le poste perd son alimentation, la simulation compare sa consommation à la reprise de
          la saison et signale le déficit éventuel.
        </p>
      </fieldset>

      {#if app.simulation.message}
        <p class="refus" role="alert">{app.simulation.message}</p>
      {/if}
      <div class="actions">
        <button type="button" onclick={fermer}>Annuler</button>
        <button type="submit" class="principal"
          >{posteEdite ? 'Enregistrer' : 'Poser le poste'}</button
        >
      </div>
    </form>
  {/if}
</dialog>

<style>
  dialog {
    width: min(480px, calc(100vw - 32px));
    padding: 18px;
    color: var(--encre);
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre);
  }
  dialog::backdrop {
    background: rgb(15 23 42 / 45%);
  }
  form {
    display: grid;
    gap: 10px;
  }
  h2 {
    margin: 0;
    font-size: 17px;
  }
  label {
    display: grid;
    gap: 3px;
    font-size: 13px;
  }
  .ligne {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }
  fieldset {
    display: grid;
    gap: 8px;
    border: 1px solid var(--bordure);
    border-radius: 8px;
    padding: 8px 10px;
  }
  legend {
    font-weight: 600;
    font-size: 13px;
  }
  p {
    margin: 0;
    font-size: 12px;
  }
  .refus {
    border-left: 3px solid #dc3c3d;
    padding-left: 6px;
    font-size: 13px;
  }
  .actions {
    display: flex;
    justify-content: flex-end;
    gap: 6px;
  }
  .principal {
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
  }
</style>
