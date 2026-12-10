<!--
  Coût indicatif des lignes ajoutées par une simulation (EtatReseau.estimations) : total,
  puis détail par ligne (type, longueur, mer, zones protégées, relief) et alertes.
  Utilisé dans le panneau Simulation et dans la comparaison avec une simulation sauvegardée.
-->
<script lang="ts">
  import type { EstimationCout } from '../lib/types';

  interface Props {
    estimations: EstimationCout[];
    /** Nom affiché d'une ligne (ajoutée) à partir de son identifiant. */
    nomLigne: (id: string) => string;
    /** Action facultative pour modifier une ligne (bouton ✎). */
    onmodifier?: (ligneId: string) => void;
  }

  let { estimations, nomLigne, onmodifier }: Props = $props();

  const total = $derived(estimations.reduce((somme, e) => somme + (e.cout ?? 0), 0));
  const incomplet = $derived(estimations.some((e) => e.cout === null));
  const devise = $derived(estimations[0]?.devise ?? '');

  function nombre(valeur: number, decimales = 1): string {
    return valeur.toLocaleString('fr-FR', {
      minimumFractionDigits: decimales,
      maximumFractionDigits: decimales,
    });
  }
</script>

{#if estimations.length}
  <section>
    <h2>Coût estimé des lignes</h2>
    <p class="total">
      <strong>{nombre(total, 2)} {devise}</strong>
      <span class="discret"
        >{incomplet ? 'au moins, ' : ''}indicatif — paramètres : config/couts.yaml</span
      >
    </p>
    <ul>
      {#each estimations as e (e.ligne_id)}
        <li>
          <div class="entete">
            <strong>{nomLigne(e.ligne_id)}</strong>
            {#if onmodifier}
              <button
                onclick={() => onmodifier(e.ligne_id)}
                aria-label="Modifier {nomLigne(e.ligne_id)}"
                title="Changer le type de liaison ou la tension">✎</button
              >
            {/if}
          </div>
          <div class="discret">
            {e.libelle_type} · {e.tension_kv} kV
            {#if e.longueur_km !== null}
              · {nombre(e.longueur_km)} km
            {/if}
            {#if e.cout !== null}
              · <strong class="cout">{nombre(e.cout, 2)} {e.devise}</strong>
            {/if}
          </div>
          <ul class="details">
            {#if e.km_mer > 0}
              <li>Mer : {nombre(e.km_mer)} km (câble sous-marin)</li>
            {/if}
            {#each e.zones as zone (zone.categorie)}
              <li>{zone.libelle} : {nombre(zone.km)} km (× {zone.multiplicateur})</li>
            {/each}
            {#if e.relief}
              <li>
                Relief : {e.relief.classe} — {nombre(e.relief.m_par_km, 0)} m de dénivelé par km, point
                haut {nombre(e.relief.altitude_max_m, 0)} m (× {e.relief.multiplicateur})
              </li>
            {/if}
          </ul>
          {#each e.alertes as alerte (alerte)}
            <p class="alerte"><span aria-hidden="true">⚠</span> {alerte}</p>
          {/each}
        </li>
      {/each}
    </ul>
  </section>
{/if}

<style>
  h2 {
    margin: 12px 0 6px;
  }
  .total {
    margin: 0 0 6px;
    display: grid;
  }
  .total strong {
    font-size: 18px;
  }
  .total span {
    font-size: 12px;
  }
  ul {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 6px;
  }
  li {
    border: 1px solid var(--bordure);
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 13px;
  }
  .entete {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
  }
  .details {
    margin-top: 4px;
    gap: 2px;
  }
  .details li {
    border: none;
    padding: 0;
    font-size: 12px;
  }
  .details li::before {
    content: '· ';
  }
  .cout {
    color: var(--encre);
  }
  .alerte {
    margin: 4px 0 0;
    padding-left: 6px;
    border-left: 3px solid #fbb315;
    font-size: 12px;
  }
</style>
