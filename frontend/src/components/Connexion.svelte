<script lang="ts">
  import { messageErreur } from '../lib/api';

  let {
    onConnect,
  }: {
    onConnect: (username: string, motDePasse: string) => Promise<void>;
  } = $props();

  let username = $state('');
  let motDePasse = $state('');
  let erreur = $state<string | null>(null);
  let chargement = $state(false);

  async function soumettre(evenement: SubmitEvent) {
    evenement.preventDefault();
    erreur = null;
    chargement = true;
    try {
      await onConnect(username, motDePasse);
    } catch (cause) {
      erreur = messageErreur(cause);
    } finally {
      chargement = false;
    }
  }
</script>

<main class="connexion">
  <form onsubmit={soumettre}>
    <h1>Connexion</h1>
    <label for="username">Nom d'utilisateur</label>
    <input
      id="username"
      type="text"
      autocomplete="username"
      bind:value={username}
      required
      maxlength="150"
    />
    <label for="mot-de-passe">Mot de passe</label>
    <input
      id="mot-de-passe"
      type="password"
      autocomplete="current-password"
      bind:value={motDePasse}
      required
      maxlength="1024"
    />
    {#if erreur}
      <p class="erreur" role="alert">{erreur}</p>
    {/if}
    <button class="actif" type="submit" disabled={chargement}>
      {chargement ? 'Connexion…' : 'Se connecter'}
    </button>
  </form>
</main>

<style>
  .connexion {
    display: grid;
    place-items: center;
    min-height: 100dvh;
    padding: 20px;
  }
  form {
    display: grid;
    gap: 12px;
    width: min(100%, 380px);
    padding: 28px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon);
    box-shadow: var(--ombre);
  }
  h1 {
    margin: 0 0 8px;
    font-size: 22px;
  }
  label {
    font-weight: 600;
  }
  input {
    padding: 9px 10px;
    width: 100%;
    min-width: 0;
    font-size: 16px;
  }
  button {
    margin-top: 8px;
    padding: 9px 12px;
  }
  .erreur {
    margin: 0;
    color: #8a1c13;
  }
</style>
