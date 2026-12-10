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
    class="popup panneau"
    style:--gauche="{position.gauche}px"
    style:--haut="{position.haut}px"
    role="dialog"
    aria-label="Détails"
  >
    <button class="fermer" onclick={fermer} aria-label="Fermer">×</button>

    {#if ligne}
      <h3>{ligne.nom}</h3>
      <p class="discret">
        Ligne {ligne.id} · {ligne.tension_kv} kV{ligne.longueur_km
          ? ` · ${ligne.longueur_km} km`
          : ''}
      </p>
      {#if etatLigne && definitionEtat}
        <p>
          <span class="pastille" style:border="2px solid {definitionEtat.style.couleur}">
            {definitionEtat.libelle}
          </span>
          <span class="discret">— {LIBELLES_SOURCE[etatLigne.source]}</span>
        </p>
        {#if etatLigne.debut}
          <p class="discret">{formaterPeriode(etatLigne.debut, etatLigne.fin)}</p>
        {/if}
        {#if etatLigne.annotation}
          <p>{etatLigne.reference ? `[${etatLigne.reference}] ` : ''}{etatLigne.annotation}</p>
        {/if}
      {:else if app.etat?.temporalite === null}
        <p class="discret">État non renseigné pour cette date.</p>
      {/if}
      {#if transit}
        <p>
          Transit : <strong>{Math.abs(transit.valeur_mw).toFixed(1)} MW</strong>
          ({transit.valeur_mw >= 0 ? nomPoste(ligne.poste_a) : nomPoste(ligne.poste_b)} →
          {transit.valeur_mw >= 0 ? nomPoste(ligne.poste_b) : nomPoste(ligne.poste_a)})
        </p>
      {/if}
      {#if risque}
        <p class="alerte">
          ⚠ Ligne critique : sa perte couperait {risque.postes_coupes
            .map(nomPoste)
            .join(', ')}{risque.deficit_total_mw
            ? ` (déficit de secours ${risque.deficit_total_mw.toFixed(1)} MW)`
            : ''}.
        </p>
      {/if}
      <h4>Contraintes liées</h4>
      <ListeContraintes {contraintes} {config} vide="Aucune contrainte liée à cette ligne." />
      {#if etatLigne && !accesLocal.horsConnexion}
        <div class="actions">
          <button onclick={() => simuler(ligne.id)}>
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
      <h3>{poste.nom}</h3>
      <p class="discret">
        {config.types_postes[poste.type]?.libelle ?? poste.type} · {poste.tension_kv} kV
      </p>
      {#if bilan}
        <p class={bilan.deficit_mw ? 'alerte' : ''}>
          Secours ({bilan.statut}) : {bilan.consommation_mw?.toFixed(1) ?? '?'} MW à reprendre,
          {bilan.reprise_mw?.toFixed(1) ?? '?'} MW possibles{bilan.deficit_mw
            ? `, déficit ${bilan.deficit_mw.toFixed(1)} MW`
            : ''}.
        </p>
      {/if}
      {#if transformateurs.length}
        <p class="discret">
          {transformateurs.map((t) => `${t.nom} (${t.puissance_mva} MVA)`).join(' · ')}
        </p>
      {/if}
      <h4>Contraintes liées</h4>
      <ListeContraintes {contraintes} {config} vide="Aucune contrainte liée à ce poste." />
      {#if app.etat?.temporalite}
        <div class="actions">
          <button onclick={() => (app.posteDetaille = poste.id)}>Voir le sous-schéma</button>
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
    box-shadow: var(--ombre);
    overflow-wrap: anywhere;
  }
  h3 {
    margin: 0 24px 2px 0;
    font-size: 16px;
  }
  h4 {
    margin: 12px 0 6px;
    font-size: 12px;
    color: var(--encre-secondaire);
  }
  p {
    margin: 6px 0;
  }
  .fermer {
    position: absolute;
    top: 6px;
    right: 6px;
    min-width: 36px;
    min-height: 36px;
    border: none;
    font-size: 18px;
    line-height: 1;
  }
  .alerte {
    background: #fff6e0;
    border-left: 3px solid #fbb315;
    padding: 4px 8px;
  }
  .actions {
    margin-top: 10px;
    display: flex;
    gap: 6px;
  }
  @media (max-width: 600px) {
    .popup {
      inset: auto 8px max(8px, env(safe-area-inset-bottom)) 8px;
      width: auto;
      max-height: 58dvh;
    }
  }
</style>
