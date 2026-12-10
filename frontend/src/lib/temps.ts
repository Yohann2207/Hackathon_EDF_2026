/**
 * Dates de l'interface : chaînes « AAAA-MM-JJTHH:MM » en heure locale, sans fuseau.
 * C'est le format du champ <input type="datetime-local"> et celui attendu par l'API.
 */

const deuxChiffres = (n: number) => String(n).padStart(2, '0');

/** Date JavaScript → « AAAA-MM-JJTHH:MM » (heure locale). */
export function versChaine(date: Date): string {
  return (
    `${date.getFullYear()}-${deuxChiffres(date.getMonth() + 1)}-${deuxChiffres(date.getDate())}` +
    `T${deuxChiffres(date.getHours())}:${deuxChiffres(date.getMinutes())}`
  );
}

/** « AAAA-MM-JJTHH:MM[:SS] » → Date (sans fuseau : interprétée en heure locale). */
export function versDate(texte: string): Date {
  return new Date(texte);
}

/** Décale une date d'un nombre d'heures (négatif pour reculer). */
export function decaler(texte: string, heures: number): string {
  const date = versDate(texte);
  date.setHours(date.getHours() + heures);
  return versChaine(date);
}

/** Tronque à l'heure pleine. */
export function heurePleine(texte: string): string {
  const date = versDate(texte);
  date.setMinutes(0, 0, 0);
  return versChaine(date);
}

/** Nombre d'heures (fractionnaire) entre deux dates. */
export function ecartHeures(debut: string, fin: string): number {
  return (versDate(fin).getTime() - versDate(debut).getTime()) / 3_600_000;
}

const formatDateHeure = new Intl.DateTimeFormat('fr-FR', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

const formatCourt = new Intl.DateTimeFormat('fr-FR', {
  day: '2-digit',
  month: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
});

/** « mer. 10 déc. 2026, 14:00 » */
export function formaterDateHeure(texte: string): string {
  return formatDateHeure.format(versDate(texte));
}

/** « 10/12 14:00 » */
export function formaterCourt(texte: string): string {
  return formatCourt.format(versDate(texte));
}

/** Période lisible : « du 10/12 08:00 au 12/12 17:00 » ou « depuis le 10/12 08:00 ». */
export function formaterPeriode(debut: string | null, fin: string | null): string {
  if (!debut) return '';
  return fin
    ? `du ${formaterCourt(debut)} au ${formaterCourt(fin)}`
    : `depuis le ${formaterCourt(debut)}`;
}
