/** Outils de couleur pour l'affichage des gravités et des états. */

/** Encre lisible (presque noire ou blanche) sur un fond donné (« #rrggbb »). */
export function encreSur(fond: string): string {
  const valeur = Number.parseInt(fond.replace('#', ''), 16);
  const [r, g, b] = [(valeur >> 16) & 255, (valeur >> 8) & 255, valeur & 255].map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return luminance > 0.35 ? '#0b0b0b' : '#ffffff';
}

/** Icône associée au rang d'une gravité (doublée d'un libellé : jamais la couleur seule). */
export function iconeGravite(rang: number): string {
  if (rang >= 3) return '⛔';
  if (rang === 2) return '⚠';
  return 'ℹ';
}
