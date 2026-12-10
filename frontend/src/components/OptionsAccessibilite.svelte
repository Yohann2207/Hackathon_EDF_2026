<script lang="ts">
  import { onMount } from 'svelte';
  import {
    enregistrerPreferences,
    estFiltreDaltonisme,
    preferences,
  } from '../lib/accessibilite.svelte';

  let lectureVocaleDisponible = $state(false);

  onMount(() => {
    lectureVocaleDisponible = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
  });

  function changerPreference(cle: 'dyslexie' | 'voixActive', evenement: Event): void {
    preferences[cle] = (evenement.currentTarget as HTMLInputElement).checked;
    enregistrerPreferences();
  }

  function changerFiltreDaltonisme(evenement: Event): void {
    const valeur = (evenement.currentTarget as HTMLSelectElement).value;
    if (!estFiltreDaltonisme(valeur)) {
      throw new Error(`Type de filtre daltonisme inconnu : ${valeur}`);
    }
    preferences.filtreDaltonisme = valeur;
    enregistrerPreferences();
  }
</script>

<section class="accessibilite" aria-labelledby="titre-options-accessibilite">
  <h2 id="titre-options-accessibilite">Options d’affichage et de lecture</h2>

  <label class="option filtre">
    <span>
      Filtre visuel daltonisme
      <small>Choisissez le profil de couleurs à adapter.</small>
    </span>
    <select
      aria-label="Type de filtre daltonisme"
      value={preferences.filtreDaltonisme}
      onchange={changerFiltreDaltonisme}
    >
      <option value="aucun">Désactivé</option>
      <option value="protanopie">Protanopie (rouge)</option>
      <option value="deuteranopie">Deutéranopie (vert)</option>
      <option value="tritanopie">Tritanopie (bleu-jaune)</option>
      <option value="achromatopsie">Achromatopsie (sans couleurs)</option>
    </select>
  </label>

  <label class="option">
    <input
      type="checkbox"
      checked={preferences.dyslexie}
      onchange={(evenement) => changerPreference('dyslexie', evenement)}
    />
    <span>
      Police adaptée à la dyslexie
      <small>Police OpenDyslexic et espacement de lecture renforcé.</small>
    </span>
  </label>

  <label class="option">
    <input
      type="checkbox"
      checked={preferences.voixActive}
      disabled={!lectureVocaleDisponible && !preferences.voixActive}
      onchange={(evenement) => changerPreference('voixActive', evenement)}
    />
    <span>
      Lecture vocale au clic
      <small>
        {lectureVocaleDisponible
          ? 'Lit à voix haute les libellés des boutons, menus et éléments du schéma.'
          : 'La lecture vocale n’est pas prise en charge par ce navigateur.'}
      </small>
    </span>
  </label>
</section>

<style>
  .accessibilite {
    display: grid;
    gap: 16px;
  }
  .accessibilite h2 {
    margin: 0;
  }
  .option {
    display: flex;
    gap: 10px;
    align-items: flex-start;
    cursor: pointer;
  }
  .option input {
    flex: 0 0 auto;
    margin-top: 3px;
  }
  .filtre {
    flex-direction: column;
  }
  .filtre select {
    width: 100%;
  }
  .option:has(input:disabled) {
    cursor: not-allowed;
  }
  small {
    display: block;
    margin-top: 3px;
    color: var(--encre-secondaire);
    font-size: 12px;
  }
</style>
