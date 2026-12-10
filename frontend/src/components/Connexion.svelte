<!--
  Écran de connexion : à gauche, présentation de l'application sur fond bleu EDF avec un
  réseau stylisé animé (postes et flux) ; à droite, le formulaire (nom d'utilisateur et mot
  de passe). Le nom de l'application n'est pas encore connu (la configuration exige une
  session) : le texte reste générique.
-->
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
  let motDePasseVisible = $state(false);

  /** Réseau décoratif : postes (x, y) et liaisons entre eux (indices). */
  const NOEUDS: [number, number][] = [
    [300, 70],
    [318, 150],
    [262, 190],
    [340, 230],
    [210, 250],
    [290, 300],
    [350, 330],
    [180, 350],
    [250, 390],
    [330, 420],
    [215, 470],
    [300, 500],
    [265, 560],
  ];
  const LIAISONS: [number, number][] = [
    [0, 1],
    [1, 2],
    [1, 3],
    [2, 4],
    [2, 5],
    [3, 6],
    [4, 7],
    [5, 6],
    [5, 8],
    [7, 8],
    [6, 9],
    [8, 10],
    [9, 11],
    [10, 11],
    [11, 12],
    [8, 9],
  ];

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
  <section class="presentation" aria-hidden="true">
    <svg class="reseau" viewBox="0 0 520 620" preserveAspectRatio="xMidYMid meet">
      <defs>
        <radialGradient id="lueur-poste">
          <stop offset="0" stop-color="#ff5e11" stop-opacity="0.75" />
          <stop offset="1" stop-color="#ff5e11" stop-opacity="0" />
        </radialGradient>
      </defs>
      {#each LIAISONS as [a, b], i (i)}
        <line
          x1={NOEUDS[a][0]}
          y1={NOEUDS[a][1]}
          x2={NOEUDS[b][0]}
          y2={NOEUDS[b][1]}
          stroke="#ffffff"
          stroke-opacity="0.28"
          stroke-width="2"
        />
        <line
          class="flux"
          style:animation-delay="{-i * 0.37}s"
          style:animation-duration="{2.4 + (i % 4) * 0.5}s"
          x1={NOEUDS[a][0]}
          y1={NOEUDS[a][1]}
          x2={NOEUDS[b][0]}
          y2={NOEUDS[b][1]}
          stroke={i % 3 === 0 ? '#ff8a4c' : '#9cc3ff'}
          stroke-width="3"
          stroke-linecap="round"
          stroke-dasharray="0.1 18"
        />
      {/each}
      {#each NOEUDS as [x, y], i (i)}
        {#if i % 4 === 0}
          <circle
            class="lueur"
            style:animation-delay="{-i * 0.5}s"
            cx={x}
            cy={y}
            r="22"
            fill="url(#lueur-poste)"
          />
        {/if}
        <circle cx={x} cy={y} r="6" fill="#001a70" stroke="#ffffff" stroke-width="2.5" />
      {/each}
    </svg>
    <div class="texte-presentation">
      <img class="logo-blanc" src="/edf-logo.svg" alt="" />
      <h2>Réseau HTB</h2>
      <p class="accroche">Visualisation dynamique et temporelle du réseau très haute tension.</p>
      <ul>
        <li><span>⟲</span> Voyagez dans le temps, de l’historique au programme de travaux</li>
        <li><span>⚡</span> Repérez les risques N-1 et les postes à secourir</li>
        <li><span>✂</span> Simulez des consignations et comparez deux situations</li>
      </ul>
    </div>
  </section>

  <section class="formulaire">
    <form onsubmit={soumettre}>
      <img class="logo" src="/edf-logo.svg" alt="EDF — Électricité de France" />
      <div>
        <h1>Connexion</h1>
        <p class="discret">Identifiez-vous pour accéder au réseau.</p>
      </div>
      <label for="username">Nom d'utilisateur</label>
      <div class="champ">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="8" r="4" />
          <path d="M4 21a8 8 0 0 1 16 0" />
        </svg>
        <input
          id="username"
          type="text"
          autocomplete="username"
          bind:value={username}
          required
          maxlength="150"
        />
      </div>
      <label for="mot-de-passe">Mot de passe</label>
      <div class="champ">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect x="4" y="10" width="16" height="11" rx="2.5" />
          <path d="M8 10V7a4 4 0 0 1 8 0v3" />
        </svg>
        <input
          id="mot-de-passe"
          type={motDePasseVisible ? 'text' : 'password'}
          autocomplete="current-password"
          bind:value={motDePasse}
          required
          maxlength="1024"
        />
        <button
          type="button"
          class="voir fantome"
          aria-label={motDePasseVisible ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}
          aria-pressed={motDePasseVisible}
          onclick={() => (motDePasseVisible = !motDePasseVisible)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
            <circle cx="12" cy="12" r="3" />
            {#if motDePasseVisible}<path d="M4 4l16 16" />{/if}
          </svg>
        </button>
      </div>
      {#if erreur}
        <p class="erreur" role="alert">{erreur}</p>
      {/if}
      <button class="primaire envoyer" type="submit" disabled={chargement}>
        {#if chargement}<span class="rotation" aria-hidden="true"></span>{/if}
        {chargement ? 'Connexion…' : 'Se connecter'}
      </button>
      <p class="mention discret">Prototype — hackathon EDF × Université de Corse</p>
    </form>
  </section>
</main>

<style>
  .connexion {
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(360px, 1fr);
    min-height: 100dvh;
    background: var(--surface);
  }

  /* Présentation : fond bleu EDF et réseau animé. */
  .presentation {
    position: relative;
    display: grid;
    align-items: end;
    overflow: hidden;
    padding: 48px;
    color: #ffffff;
    background:
      radial-gradient(circle at 80% 15%, rgb(16 87 200 / 0.55), transparent 55%),
      radial-gradient(circle at 10% 90%, rgb(255 94 17 / 0.25), transparent 45%),
      linear-gradient(160deg, #001a70 0%, #07387a 60%, #0a2f6b 100%);
  }
  .presentation::after {
    content: '';
    position: absolute;
    inset: 0;
    background-image: radial-gradient(rgb(255 255 255 / 0.08) 1px, transparent 1px);
    background-size: 22px 22px;
    pointer-events: none;
  }
  .reseau {
    position: absolute;
    top: 4%;
    right: 2%;
    width: min(62%, 560px);
    height: 92%;
    opacity: 0.95;
  }
  .flux {
    animation: flux linear infinite;
  }
  @keyframes flux {
    to {
      stroke-dashoffset: -36.2;
    }
  }
  .lueur {
    transform-box: fill-box;
    transform-origin: center;
    animation: lueur 3s ease-in-out infinite;
  }
  @keyframes lueur {
    50% {
      opacity: 0.35;
      transform: scale(0.75);
    }
  }
  .texte-presentation {
    position: relative;
    z-index: 1;
    max-width: 460px;
  }
  .logo-blanc {
    width: 92px;
    height: auto;
    padding: 8px 10px;
    margin-bottom: 26px;
    background: #ffffff;
    border-radius: 10px;
  }
  .presentation h2 {
    margin: 0 0 10px;
    font-size: clamp(30px, 3.4vw, 44px);
    line-height: 1.05;
    letter-spacing: -0.02em;
    text-transform: none;
    color: #ffffff;
  }
  .accroche {
    margin: 0 0 24px;
    font-size: 17px;
    line-height: 1.45;
    color: rgb(255 255 255 / 0.85);
  }
  ul {
    display: grid;
    gap: 10px;
    margin: 0;
    padding: 0;
    list-style: none;
    color: rgb(255 255 255 / 0.9);
  }
  li {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  li span {
    display: inline-grid;
    place-items: center;
    width: 30px;
    height: 30px;
    flex: 0 0 auto;
    border-radius: 8px;
    background: rgb(255 255 255 / 0.12);
    color: #ffb08a;
  }

  /* Formulaire. */
  .formulaire {
    display: grid;
    place-items: center;
    padding: 32px;
  }
  form {
    display: grid;
    gap: 10px;
    width: min(100%, 360px);
  }
  .logo {
    width: 84px;
    height: auto;
    margin-bottom: 18px;
  }
  h1 {
    margin: 0 0 2px;
    font-size: 26px;
    letter-spacing: -0.01em;
    color: var(--titre-panneau);
  }
  form > div > .discret {
    margin: 0 0 12px;
    font-size: 13px;
  }
  label {
    margin-top: 4px;
    font-size: 13px;
    font-weight: 600;
    color: var(--texte-libelle);
  }
  .champ {
    position: relative;
    display: flex;
    align-items: center;
  }
  .champ > svg {
    position: absolute;
    left: 12px;
    width: 18px;
    height: 18px;
    fill: none;
    stroke: var(--encre-secondaire);
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
    pointer-events: none;
  }
  input {
    width: 100%;
    min-width: 0;
    min-height: 44px;
    padding: 10px 44px 10px 40px;
    font-size: 15px;
    border-radius: 10px;
  }
  .voir {
    position: absolute;
    right: 4px;
    width: 36px;
    height: 36px;
    padding: 0;
  }
  .voir svg {
    width: 18px;
    height: 18px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .envoyer {
    min-height: 46px;
    margin-top: 12px;
    font-size: 15px;
    font-weight: 650;
    border-radius: 10px;
  }
  .envoyer .rotation {
    width: 16px;
    height: 16px;
    border-color: rgb(255 255 255 / 0.35);
    border-top-color: #ffffff;
  }
  .erreur {
    margin: 4px 0 0;
    padding: 8px 10px;
    color: #8a1c13;
    background: #fff1f0;
    border-left: 3px solid var(--danger);
    border-radius: 6px;
  }
  .mention {
    margin: 18px 0 0;
    text-align: center;
    font-size: 11px;
  }
  @media (max-width: 860px) {
    .connexion {
      grid-template-columns: minmax(0, 1fr);
    }
    .presentation {
      display: none;
    }
  }
</style>
