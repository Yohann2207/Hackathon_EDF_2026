<!--
  Fenêtre de détail d'une ligne ou d'un poste choisi sur le schéma : état et période,
  annotation, transit, contraintes, risque N-1, bilan de secours, transformateurs.
-->
<script lang="ts">
  import { lireTexteVocalement, preferences } from '../lib/accessibilite.svelte';
  import { accesLocal } from '../lib/accesLocal.svelte';
  import { app, basculerLigneSimulee, changerMode, scenarioCourant } from '../lib/etat.svelte';
  import { formaterPeriode } from '../lib/temps';
  import type { Contrainte } from '../lib/types';
  import ListeContraintes from './ListeContraintes.svelte';

  const LARGEUR = 360;
  const LIBELLES_SOURCE = {
    historique: 'historique',
    previsionnel: 'programme prévisionnel',
    defaut: 'aucune période connue (état par défaut)',
    simulation: 'simulation',
  } as const;

  const selection = $derived(app.selection);
  const config = $derived(app.config);
  let elementPopup: HTMLDivElement | undefined = $state();
  const ligne = $derived(
    selection?.type === 'ligne' ? app.reseau?.lignes.find((l) => l.id === selection.id) : undefined,
  );
  const poste = $derived(
    selection?.type === 'poste' ? app.reseau?.postes.find((p) => p.id === selection.id) : undefined,
  );
  const etatLigne = $derived(
    ligne ? app.etat?.lignes.find((e) => e.ligne_id === ligne.id) : undefined,
  );
  const definitionEtat = $derived(config && etatLigne ? config.etats[etatLigne.etat] : undefined);
  const transit = $derived(
    ligne ? app.transits?.transits.find((t) => t.ligne_id === ligne.id) : undefined,
  );
  const risque = $derived(
    ligne ? app.etat?.risques_n1.find((r) => r.ligne_id === ligne.id) : undefined,
  );
  const lignesDuPoste = $derived(
    new Set(
      poste
        ? (app.reseau?.lignes ?? [])
            .filter((l) => l.poste_a === poste.id || l.poste_b === poste.id)
            .map((l) => l.id)
        : [],
    ),
  );
  const contraintes = $derived.by((): Contrainte[] => {
    const toutes = app.etat?.contraintes ?? [];
    if (ligne) {
      return toutes.filter(
        (c) => c.lignes.includes(ligne.id) || c.lignes_declenchantes.includes(ligne.id),
      );
    }
    if (poste) {
      return toutes.filter(
        (c) => c.postes.includes(poste.id) || c.lignes.some((id) => lignesDuPoste.has(id)),
      );
    }
    return [];
  });
  const bilan = $derived(
    poste
      ? (app.etat?.secours.find((b) => b.poste_id === poste.id) ??
          app.etat?.risques_n1.flatMap((r) => r.bilans).find((b) => b.poste_id === poste.id))
      : undefined,
  );
  const transformateurs = $derived(
    poste ? (app.reseau?.transformateurs ?? []).filter((t) => t.poste_id === poste.id) : [],
  );
  const position = $derived.by(() => {
    if (!selection) return { gauche: 0, haut: 0 };
    return {
      gauche: Math.max(8, Math.min(selection.x + 16, window.innerWidth - LARGEUR - 16)),
      haut: Math.max(8, Math.min(selection.y + 16, window.innerHeight - 360)),
    };
  });

  function texteDetails(noeud: Node): string {
    if (noeud instanceof HTMLButtonElement) return '';
    if (noeud.nodeType === Node.TEXT_NODE) return noeud.textContent ?? '';
    return Array.from(noeud.childNodes).map(texteDetails).filter(Boolean).join(' ');
  }

  $effect(() => {
    const id = selection?.id;
    if (!id || !preferences.voixActive) return;
    void [
      ligne?.nom,
      poste?.nom,
      etatLigne?.etat,
      etatLigne?.annotation,
      transit?.valeur_mw,
      risque?.deficit_total_mw,
      contraintes.length,
      bilan?.statut,
      transformateurs.length,
    ];

    const frame = window.requestAnimationFrame(() => {
      if (!elementPopup || app.selection?.id !== id) return;
      lireTexteVocalement(texteDetails(elementPopup), 5000);
    });
    return () => window.cancelAnimationFrame(frame);
  });

  function nomPoste(id: string): string {
    return app.reseau?.postes.find((p) => p.id === id)?.nom ?? id;
  }

  function simuler(ligneId: string) {
    if (app.mode !== 'simulation') changerMode('simulation');
    basculerLigneSimulee(ligneId);
  }

  function fermer() {
    app.selection = null;
  }
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && fermer()} />

{#if selection && config && (ligne || poste)}
  <div
    bind:this={elementPopup}
    class="popup"
    style:--gauche="{position.gauche}px"
    style:--haut="{position.haut}px"
    style:--teinte={ligne
      ? (definitionEtat?.style.couleur ?? 'var(--bordure-forte)')
      : 'var(--accent-hover)'}
    role="dialog"
    aria-label="Détails"
  >
    <button class="fermer fantome" onclick={fermer} aria-label="Fermer">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
    </button>

    {#if ligne}
      <p class="surtitre">
        Ligne · {ligne.tension_kv} kV{ligne.longueur_km ? ` · ${ligne.longueur_km} km` : ''}
      </p>
      <h3>{ligne.nom}</h3>
      {#if etatLigne && definitionEtat}
        <p class="etat">
          <span class="pastille etat-ligne">
            <span class="puce" style:background={definitionEtat.style.couleur}></span>
            {definitionEtat.libelle}
          </span>
          <span class="discret">{LIBELLES_SOURCE[etatLigne.source]}</span>
        </p>
        {#if etatLigne.debut}
          <p class="discret periode">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <rect x="3.5" y="5" width="17" height="15" rx="2" />
              <path d="M3.5 10h17M8 3v4m8-4v4" />
            </svg>
            {formaterPeriode(etatLigne.debut, etatLigne.fin)}
          </p>
        {/if}
        {#if etatLigne.annotation}
          <p class="annotation">
            {etatLigne.reference ? `[${etatLigne.reference}] ` : ''}{etatLigne.annotation}
          </p>
        {/if}
      {:else if app.etat?.temporalite === null}
        <p class="discret">État non renseigné pour cette date.</p>
      {/if}
      {#if transit}
        <dl class="mesures">
          <div>
            <dt>Transit</dt>
            <dd><strong>{Math.abs(transit.valeur_mw).toFixed(1)} MW</strong></dd>
          </div>
          <div>
            <dt>Sens</dt>
            <dd>
              {transit.valeur_mw >= 0 ? nomPoste(ligne.poste_a) : nomPoste(ligne.poste_b)} →
              {transit.valeur_mw >= 0 ? nomPoste(ligne.poste_b) : nomPoste(ligne.poste_a)}
            </dd>
          </div>
        </dl>
      {/if}
      {#if risque}
        <p class="alerte">
          <strong>Ligne critique</strong> : sa perte couperait {risque.postes_coupes
            .map(nomPoste)
            .join(', ')}{risque.deficit_total_mw
            ? ` (déficit de secours ${risque.deficit_total_mw.toFixed(1)} MW)`
            : ''}.
        </p>
      {/if}
      <h4>Contraintes liées <span class="compteur">{contraintes.length}</span></h4>
      <ListeContraintes {contraintes} {config} vide="Aucune contrainte liée à cette ligne." />
      {#if etatLigne && !accesLocal.horsConnexion}
        <div class="actions">
          <button class="primaire" onclick={() => simuler(ligne.id)}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="6" cy="6" r="3" />
              <circle cx="6" cy="18" r="3" />
              <path d="M8.1 8.1 20 20M8.1 15.9 20 4" />
            </svg>
            {scenarioCourant().horsService.includes(ligne.id) ||
            scenarioCourant().enService.includes(ligne.id)
              ? 'Annuler la simulation'
              : etatLigne.en_service === false
                ? 'Simuler sa remise en service'
                : 'Simuler sa mise hors service'}
          </button>
        </div>
      {/if}
    {:else if poste}
      <p class="surtitre">
        {config.types_postes[poste.type]?.libelle ?? poste.type} · {poste.tension_kv} kV
      </p>
      <h3>{poste.nom}</h3>
      {#if bilan}
        <dl class="mesures" class:deficit={bilan.deficit_mw}>
          <div>
            <dt>À reprendre</dt>
            <dd><strong>{bilan.consommation_mw?.toFixed(1) ?? '?'} MW</strong></dd>
          </div>
          <div>
            <dt>Reprise possible</dt>
            <dd><strong>{bilan.reprise_mw?.toFixed(1) ?? '?'} MW</strong></dd>
          </div>
          <div>
            <dt>Secours</dt>
            <dd>
              {bilan.statut}{bilan.deficit_mw ? ` · déficit ${bilan.deficit_mw.toFixed(1)} MW` : ''}
            </dd>
          </div>
        </dl>
      {/if}
      {#if transformateurs.length}
        <ul class="transformateurs">
          {#each transformateurs as t (t.id)}
            <li>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="9" cy="12" r="5" />
                <circle cx="15" cy="12" r="5" />
              </svg>
              {t.nom} <span class="discret">{t.puissance_mva} MVA</span>
            </li>
          {/each}
        </ul>
      {/if}
      <h4>Contraintes liées <span class="compteur">{contraintes.length}</span></h4>
      <ListeContraintes {contraintes} {config} vide="Aucune contrainte liée à ce poste." />
      {#if app.etat?.temporalite}
        <div class="actions">
          <button class="primaire" onclick={() => (app.posteDetaille = poste.id)}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M4 7h16M7 7v10m10-10v10M4 17h16M12 3v4m0 10v4" />
            </svg>
            Voir le sous-schéma
          </button>
        </div>
      {/if}
    {/if}
  </div>
{/if}

<style>
  .popup {
    position: fixed;
    left: var(--gauche);
    top: var(--haut);
    width: min(360px, calc(100vw - 24px));
    z-index: 20;
    max-height: min(70dvh, calc(100dvh - var(--haut) - 8px));
    overflow: auto;
    padding: 16px 16px 14px;
    background: var(--surface);
    border: 1px solid var(--bordure);
    border-top: 4px solid var(--teinte);
    border-radius: var(--rayon);
    box-shadow: var(--ombre);
    overflow-wrap: anywhere;
    animation: apparition 140ms ease-out;
  }
  .surtitre {
    margin: 0 36px 2px 0;
    font-size: 12px;
    font-weight: 600;
    color: var(--encre-secondaire);
  }
  h3 {
    margin: 0 36px 8px 0;
    font-size: 18px;
    line-height: 1.2;
    color: var(--titre-panneau);
  }
  h4 {
    display: flex;
    align-items: center;
    gap: 6px;
    margin: 14px 0 6px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--encre-secondaire);
  }
  p {
    margin: 6px 0;
  }
  svg {
    width: 16px;
    height: 16px;
    flex: 0 0 auto;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.9;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .etat {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
  }
  .etat-ligne {
    gap: 6px;
    padding: 3px 10px;
    background: var(--surface-2);
    border: 1px solid var(--bordure);
    color: var(--encre);
  }
  .puce {
    width: 9px;
    height: 9px;
    border-radius: 50%;
  }
  .periode {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .annotation {
    padding: 7px 10px;
    background: var(--surface-2);
    border-radius: var(--rayon-moyen);
    font-size: 13px;
  }
  /* Mesures : grille clé / valeur. */
  .mesures {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(96px, 1fr));
    gap: 8px;
    margin: 10px 0 0;
    padding: 10px 12px;
    background: var(--surface-2);
    border: 1px solid var(--bordure);
    border-radius: var(--rayon-moyen);
  }
  .mesures.deficit {
    background: var(--edf-orange-pale);
    border-color: color-mix(in srgb, var(--edf-orange) 35%, transparent);
  }
  .mesures dt {
    font-size: 11px;
    color: var(--encre-secondaire);
  }
  .mesures dd {
    margin: 1px 0 0;
    font-size: 13px;
  }
  .mesures strong {
    font-size: 15px;
    color: var(--texte-valeur);
  }
  .transformateurs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin: 10px 0 0;
    padding: 0;
    list-style: none;
  }
  .transformateurs li {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 9px 3px 7px;
    font-size: 12px;
    font-weight: 600;
    background: var(--accent-clair);
    color: var(--accent-texte);
    border-radius: 999px;
  }
  .fermer {
    position: absolute;
    top: 8px;
    right: 8px;
    width: 32px;
    height: 32px;
    padding: 0;
    border-radius: 8px;
  }
  .fermer svg {
    width: 18px;
    height: 18px;
  }
  .alerte {
    margin-top: 10px;
    padding: 8px 10px;
    background: #fff6e0;
    border-left: 3px solid #fbb315;
    border-radius: 0 var(--rayon-petit) var(--rayon-petit) 0;
    font-size: 13px;
    color: #4d3800;
  }
  :global(:root[data-theme='sombre']) .alerte {
    background: #3a2f10;
    color: #ffe3a3;
  }
  .actions {
    margin-top: 14px;
    display: flex;
    gap: 6px;
  }
  .actions button {
    flex: 1;
    min-height: 36px;
  }
  @media (max-width: 600px) {
    .popup {
      inset: auto 8px max(8px, env(safe-area-inset-bottom)) 8px;
      width: auto;
      max-height: 58dvh;
    }
  }
</style>
