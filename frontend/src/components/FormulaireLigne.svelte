<!--
  Formulaire de tracé (ou de modification) d'une ligne en simulation : type de liaison
  (aérienne, souterraine… depuis couts.yaml) et tension. Le serveur estime ensuite son coût
  indicatif (longueur, mer, zones protégées, relief), affiché dans le panneau Simulation.
-->
<script lang="ts">
  import {
    app,
    fermerFormulaireLigne,
    scenarioCourant,
    validerFormulaireLigne,
  } from '../lib/etat.svelte';
  import { detailsLigneParDefaut } from '../lib/scenario';

  let dialogue: HTMLDialogElement | undefined = $state();

  const formulaire = $derived(app.simulation.formulaireLigne);
  const config = $derived(app.config);
  const ligneEditee = $derived(
    formulaire?.ligneId
      ? scenarioCourant().lignesAjoutees.find((l) => l.id === formulaire.ligneId)
      : undefined,
  );

  let typeLiaison = $state('');
  let tension = $state('');

  function nomPoste(id: string): string {
    return app.reseau?.postes.find((p) => p.id === id)?.nom ?? id;
  }

  /** Pré-remplit les champs à chaque ouverture (ligne éditée, ou valeurs par défaut). */
  $effect(() => {
    if (!formulaire || !config) {
      if (dialogue?.open) dialogue.close();
      return;
    }
    const depart = ligneEditee ?? detailsLigneParDefaut(config);
    typeLiaison = depart.type_liaison ?? Object.keys(config.liaisons.types)[0] ?? '';
    tension = String(depart.tension_kv);
    if (dialogue && !dialogue.open) dialogue.showModal();
  });

  function valider(evenement: SubmitEvent) {
    evenement.preventDefault();
    validerFormulaireLigne({ type_liaison: typeLiaison || null, tension_kv: Number(tension) });
    if (!app.simulation.formulaireLigne) dialogue?.close();
  }

  function fermer() {
    dialogue?.close();
    fermerFormulaireLigne();
  }
</script>

<dialog
  bind:this={dialogue}
  onclose={fermerFormulaireLigne}
  aria-labelledby="titre-formulaire-ligne"
>
  {#if formulaire && config}
    <form onsubmit={valider}>
      <h2 id="titre-formulaire-ligne">
        {ligneEditee ? 'Modifier la ligne' : 'Nouvelle ligne'} :
        {nomPoste(formulaire.posteA)} – {nomPoste(formulaire.posteB)}
      </h2>

      <fieldset>
        <legend>Type de liaison</legend>
        <div class="choix">
          {#each Object.entries(config.liaisons.types) as [id, libelle] (id)}
            <label class="carte" class:actif={typeLiaison === id}>
              <input type="radio" name="type-liaison" value={id} bind:group={typeLiaison} />
              {libelle}
            </label>
          {/each}
        </div>
      </fieldset>

      <label>
        Tension
        <select bind:value={tension}>
          {#each Object.entries(config.niveaux_tension) as [kv, niveau] (kv)}
            <option value={kv}>{niveau.libelle}</option>
          {/each}
        </select>
      </label>

      <p class="discret">
        Le coût indicatif est estimé à partir de la distance (× {config.liaisons.coefficient_detour}
        pour le détour), des tronçons en mer, des zones protégées traversées (IGN) et du relief (API altimétrique
        IGN). Paramètres : config/couts.yaml.
      </p>

      {#if app.simulation.message}
        <p class="refus" role="alert">{app.simulation.message}</p>
      {/if}
      <div class="actions">
        <button type="button" onclick={fermer}>Annuler</button>
        <button type="submit" class="principal"
          >{ligneEditee ? 'Enregistrer' : 'Tracer la ligne'}</button
        >
      </div>
    </form>
  {/if}
</dialog>

<style>
  dialog {
    width: min(460px, calc(100vw - 32px));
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
  fieldset {
    border: 1px solid var(--bordure);
    border-radius: 8px;
    padding: 8px 10px;
  }
  legend {
    font-weight: 600;
    font-size: 13px;
  }
  .choix {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
    gap: 6px;
  }
  .carte {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 8px;
    border: 1px solid var(--bordure);
    border-radius: 6px;
    cursor: pointer;
  }
  .carte.actif {
    border-color: var(--accent);
    background: var(--accent-clair);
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
