/**
 * Export du schéma affiché, côté navigateur : SVG (vectoriel) ou PNG (image).
 *
 * Le schéma est dessiné avec des attributs de présentation (fill, stroke…) plutôt que
 * des classes CSS : une copie du SVG garde donc son apparence en dehors de la page.
 * Le zoom en cours est annulé pour exporter le réseau entier.
 */

const ESPACE_SVG = 'http://www.w3.org/2000/svg';

function copieSansZoom(svg: SVGSVGElement): SVGSVGElement {
  const copie = svg.cloneNode(true) as SVGSVGElement;
  copie.setAttribute('xmlns', ESPACE_SVG);
  copie.querySelector('[data-zoom]')?.removeAttribute('transform');
  copie.querySelectorAll('[data-export="ignorer"]').forEach((element) => element.remove());
  return copie;
}

export function telecharger(contenu: Blob, nomFichier: string): void {
  const adresse = URL.createObjectURL(contenu);
  const lien = document.createElement('a');
  lien.href = adresse;
  lien.download = nomFichier;
  lien.click();
  URL.revokeObjectURL(adresse);
}

/** Texte SVG autonome du schéma. */
export function serialiserSvg(svg: SVGSVGElement): string {
  return new XMLSerializer().serializeToString(copieSansZoom(svg));
}

/** Télécharge le schéma au format SVG. */
export function exporterSvg(svg: SVGSVGElement, nomFichier: string): void {
  telecharger(new Blob([serialiserSvg(svg)], { type: 'image/svg+xml' }), nomFichier);
}

/** Télécharge le schéma au format PNG (largeur en pixels, hauteur proportionnelle). */
export async function exporterPng(
  svg: SVGSVGElement,
  nomFichier: string,
  largeur = 2000,
): Promise<void> {
  const [, , largeurVue, hauteurVue] = (svg.getAttribute('viewBox') ?? '0 0 1000 1000')
    .split(/\s+/)
    .map(Number);
  const hauteur = Math.round((largeur * hauteurVue) / largeurVue);
  const copie = copieSansZoom(svg);
  copie.setAttribute('width', String(largeur));
  copie.setAttribute('height', String(hauteur));

  const source = URL.createObjectURL(
    new Blob([new XMLSerializer().serializeToString(copie)], { type: 'image/svg+xml' }),
  );
  try {
    const image = new Image();
    image.src = source;
    await image.decode();
    const toile = document.createElement('canvas');
    toile.width = largeur;
    toile.height = hauteur;
    const contexte = toile.getContext('2d');
    if (!contexte) throw new Error('Canvas indisponible');
    contexte.fillStyle = '#ffffff';
    contexte.fillRect(0, 0, largeur, hauteur);
    contexte.drawImage(image, 0, 0, largeur, hauteur);
    const png = await new Promise<Blob | null>((resoudre) => toile.toBlob(resoudre, 'image/png'));
    if (!png) throw new Error("Échec de la création de l'image PNG");
    telecharger(png, nomFichier);
  } finally {
    URL.revokeObjectURL(source);
  }
}
