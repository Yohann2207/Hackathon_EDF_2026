# Jeu de données de démonstration — ENTIÈREMENT FICTIF

Aucune donnée de ce dossier ne provient d'EDF : réseau, noms de postes et de lignes,
travaux, contraintes et transits sont inventés. Les fichiers sont produits par
`scripts/generer_demo.py`, aux formats décrits dans `config/imports.yaml`.

| Fichier | Contenu | Format (`imports.yaml`) |
|---|---|---|
| `historique_etats.csv` | ~3 mois d'états de lignes avant la date de référence | `historique_csv` |
| `programme_travaux.csv` | ~2 mois de travaux prévus à partir de la date de référence | `travaux_csv` |
| `transits.csv` | transits horaires (MW) sur la période historique | `transits_csv` |
| `consommations_postes.csv` | consommation de référence des postes par semaine (MW) | `consommations_csv` |

Date de référence des fichiers fournis : **10/12/2026 00:00** (graine 2026).

## Scénarios remarquables (dates relatives à la référence)

| Quand | Ligne(s) | Situation | Contraintes attendues |
|---|---|---|---|
| J-50 | L13 | centrale MELTEM isolée | R05 (production indisponible) |
| J-35 → J-33 | L09 | régime spécial | R07 (information) |
| J-20 | L11 | antenne du cap nord ouverte | TRAMONTANE hors tension (critique), R08, secours partiel (déficit ≈ 8,5 MW) |
| J-8 | L02 | élagage | SIROCCO en antenne, R01 |
| J-1 → J+2 | L03 | travaux **en cours** à la référence | SIROCCO en antenne, R02 |
| J+5 → J+6 | L12 | interconnexion indisponible | R04 (critique) |
| J+12 | L05 + L15 | double ouverture à l'ouest | R06 (critique), PONENTE et MISTRAL en antenne |
| J+20 → J+23 | L08 | dorsale nord indisponible | R03 (reports de charge, limitation) |

Des travaux tirés au hasard (une à trois interventions par ligne) complètent ces scénarios.

Les capacités de reprise des postes (secours) sont dans `config/reseau.yaml` (`reprise_mw`).

## Régénérer

```bash
python scripts/generer_demo.py                          # référence : aujourd'hui 00:00
python scripts/generer_demo.py --reference 2026-12-11   # autre référence
python scripts/preparer_demo.py --regenerer             # régénère ET recharge la base
```
