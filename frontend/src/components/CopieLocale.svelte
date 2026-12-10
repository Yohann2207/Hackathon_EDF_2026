<script lang="ts">
  import {
    accesLocal,
    deverrouillerCopie,
    sauvegarderCopie,
    supprimerCopie,
  } from '../lib/accesLocal.svelte';
  import { api, messageErreur } from '../lib/api';

  let { mode, onOuverture }: { mode: 'preparer' | 'ouvrir'; onOuverture?: () => Promise<void> } =
    $props();
  let phrase = $state('');
  let enCours = $state(false);
  let erreur = $state('');
  let confirmation = $state('');
  let dateCopie = $derived(
    accesLocal.enregistreeLe ? new Date(accesLocal.enregistreeLe).toLocaleString('fr-FR') : null,
  );

  async function soumettre(evenement: SubmitEvent) {
    evenement.preventDefault();
    erreur = '';
    confirmation = '';
    enCours = true;
    try {
      if (mode === 'ouvrir') {
        await deverrouillerCopie(phrase);
        await onOuverture?.();
      } else {
        await sauvegarderCopie(await api.copieHorsConnexion(), phrase);
        confirmation = 'Copie prête dans ce navigateur.';
      }
      phrase = '';
    } catch (cause) {
      erreur = messageErreur(cause);
    } finally {
      enCours = false;
    }
  }

  async function effacer() {
    erreur = '';
    confirmation = '';
    try {
      await supprimerCopie();
    } catch (cause) {
      erreur = messageErreur(cause);
    }
  }
</script>

{#if dateCopie}
  <p class="discret">Copie enregistrée le {dateCopie}.</p>
{/if}

{#if mode === 'preparer' && !accesLocal.disponible}
  <p>Pour enregistrer une copie, ouvrez la version compilée sur localhost ou en HTTPS.</p>
{:else if mode === 'ouvrir' && !dateCopie}
  <p>
    Aucune copie enregistrée dans ce navigateur. Connectez-vous au serveur pour en préparer une.
  </p>
{:else}
  {#if mode === 'preparer'}
    <p>
      Choisissez une phrase de passe d’au moins 8 caractères pour protéger la copie sur cet
      appareil.
    </p>
  {/if}
  <form onsubmit={soumettre}>
    <label>
      Phrase de passe de la copie
      <input
        type="password"
        autocomplete={mode === 'preparer' ? 'new-password' : 'off'}
        bind:value={phrase}
        minlength={mode === 'preparer' ? 8 : undefined}
        required
      />
    </label>
    <button disabled={enCours} type="submit">
      {enCours
        ? 'Veuillez patienter…'
        : mode === 'ouvrir'
          ? 'Ouvrir la copie'
          : dateCopie
            ? 'Remplacer la copie'
            : 'Enregistrer la copie'}
    </button>
  </form>
{/if}

{#if erreur}
  <p class="erreur" role="alert">{erreur}</p>
{/if}
{#if confirmation}
  <p role="status">{confirmation}</p>
{/if}
{#if dateCopie}
  <button class="secondaire" type="button" disabled={enCours} onclick={effacer}
    >Effacer la copie</button
  >
{/if}

<style>
  form,
  label {
    display: grid;
    gap: 8px;
  }
  input {
    width: 100%;
    min-width: 0;
    padding: 8px;
  }
  form button,
  .secondaire {
    justify-self: start;
    min-height: 36px;
  }
  .secondaire {
    margin-top: 10px;
    border-color: var(--bordure);
    color: var(--encre);
    background: var(--surface);
  }
  .erreur {
    color: var(--encre);
    border-left: 3px solid #dc3c3d;
    padding-left: 8px;
  }
</style>
