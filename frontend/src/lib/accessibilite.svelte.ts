export type Theme = 'clair' | 'sombre';
export type FiltreDaltonisme =
  'aucun' | 'protanopie' | 'deuteranopie' | 'tritanopie' | 'achromatopsie';

const FILTRES_DALTONISME: FiltreDaltonisme[] = [
  'aucun',
  'protanopie',
  'deuteranopie',
  'tritanopie',
  'achromatopsie',
];

export const preferences = $state({
  theme: 'clair' as Theme,
  filtreDaltonisme: 'aucun' as FiltreDaltonisme,
  dyslexie: false,
  voixActive: false,
});

export function estFiltreDaltonisme(valeur: string): valeur is FiltreDaltonisme {
  return FILTRES_DALTONISME.includes(valeur as FiltreDaltonisme);
}

export function chargerPreferences(): void {
  const theme = localStorage.getItem('reseau-htb-theme');
  const filtreSauvegarde = localStorage.getItem('reseau-htb-daltonien') ?? 'aucun';
  preferences.theme = theme === 'sombre' ? 'sombre' : 'clair';
  preferences.filtreDaltonisme = estFiltreDaltonisme(filtreSauvegarde)
    ? filtreSauvegarde
    : filtreSauvegarde === 'true'
      ? 'deuteranopie'
      : 'aucun';
  preferences.dyslexie = localStorage.getItem('reseau-htb-dyslexie') === 'true';
  preferences.voixActive = localStorage.getItem('reseau-htb-voix') === 'true';
  appliquerPreferences();
}

export function enregistrerPreferences(): void {
  appliquerPreferences();
  localStorage.setItem('reseau-htb-theme', preferences.theme);
  localStorage.setItem('reseau-htb-daltonien', preferences.filtreDaltonisme);
  localStorage.setItem('reseau-htb-dyslexie', String(preferences.dyslexie));
  localStorage.setItem('reseau-htb-voix', String(preferences.voixActive));
}

export function lireTexteVocalement(texte: string, limite = 300): void {
  if (
    !preferences.voixActive ||
    !('speechSynthesis' in window) ||
    !('SpeechSynthesisUtterance' in window)
  )
    return;

  const contenu = texte.replace(/\s+/g, ' ').trim();
  if (!contenu) return;
  window.speechSynthesis.cancel();
  const parole = new SpeechSynthesisUtterance(contenu.slice(0, limite));
  parole.lang = 'fr-FR';
  window.speechSynthesis.speak(parole);
}

export function lireElementAuClic(element: Element): void {
  const cible = element.closest(
    'button, a, input, select, textarea, label, [role="button"], [role="tab"], [role="checkbox"], [role="switch"], [role="slider"]',
  );
  if (!cible || cible.getAttribute('aria-hidden') === 'true') return;
  if (cible.matches('.ligne, .poste')) return;

  let controle: Element = cible;
  if (cible instanceof HTMLLabelElement && cible.control) controle = cible.control;
  if (controle instanceof HTMLInputElement && controle.type === 'range') return;

  const libelleAccessible = controle.getAttribute('aria-label') ?? '';
  const titre = cible.getAttribute('title') ?? '';
  const etiquette =
    controle instanceof HTMLInputElement || controle instanceof HTMLSelectElement
      ? (controle.labels?.[0]?.innerText ?? '')
      : '';
  const libelle = libelleAccessible || titre || etiquette || cible.textContent || '';

  const caseACocher =
    controle instanceof HTMLInputElement &&
    (controle.type === 'checkbox' || controle.type === 'radio');
  const roleInterrupteur =
    controle.getAttribute('role') === 'checkbox' || controle.getAttribute('role') === 'switch';
  if (caseACocher || roleInterrupteur || controle.hasAttribute('aria-pressed')) {
    const actif =
      controle instanceof HTMLInputElement &&
      (controle.type === 'checkbox' || controle.type === 'radio')
        ? controle.checked
        : roleInterrupteur
          ? controle.getAttribute('aria-checked') === 'true'
          : controle.getAttribute('aria-pressed') === 'true';
    lireTexteVocalement(`${libelle}, ${actif ? 'activé' : 'désactivé'}.`);
    return;
  }

  lireTexteVocalement(libelle);
}

function appliquerPreferences(): void {
  const racine = document.documentElement;
  racine.dataset.theme = preferences.theme;
  racine.dataset.daltonien = preferences.filtreDaltonisme;
  racine.dataset.dyslexie = String(preferences.dyslexie);
}
