# Paramétrer l'application sans toucher au code

Tout le paramétrage se trouve dans `config/`. Les fichiers sont **validés au démarrage** : une
faute de frappe dans une clé, une ligne qui cite un poste inconnu ou une règle qui cite un état
inexistant empêchent le démarrage, avec un message qui indique le fichier et l'emplacement en
cause. Après une modification, relancez l'API (avec `--reload`, c'est automatique).

| Fichier | Contenu |
|---|---|
| `application.yaml` | base de données, fuseau horaire, horloge figée, CORS, limites d'import, exports |
| `reseau.yaml` | topologie : types de postes, niveaux de tension, postes, lignes, transformateurs |
| `etats.yaml` | états possibles d'une ligne et leur style (couleur, motif de tirets) |
| `couches.yaml` | couches du schéma, ordre et visibilité initiale |
| `contraintes.yaml` | gravités, types, règles topologiques, textes importés, secours, règles métier |
| `imports.yaml` | formats des fichiers importés (un adaptateur par format), classeur EDF |

## Variables d'environnement

| Variable | Effet |
|---|---|
| `HTB_CONFIG_DIR` | dossier de configuration à utiliser à la place de `config/` |
| `HTB_CHEMIN_BASE` | chemin du fichier SQLite (prioritaire sur `application.yaml`) |
| `HTB_JETON_IMPORT` | si définie, les imports via l'API exigent l'en-tête `X-Jeton-Import` |

## Recettes

**Figer l'horloge pour une démonstration** (`application.yaml`) : `maintenant_fige: "2026-12-11T10:00"`.

**Ajouter un état de ligne** (`etats.yaml`) :

```yaml
  hors_service_incident:
    libelle: Hors service (incident)
    en_service: false          # utilisé par l'analyse N-1
    style: { couleur: "#6a4ce2", pointilles: "4 4" }
```

L'état apparaît dans la légende ; une règle de `contraintes.yaml` peut le citer, et un format
d'import peut y faire correspondre une valeur du fichier (`valeurs_etat`).

**Ajouter une règle d'impact** (`contraintes.yaml`). Elle se déclenche quand toutes les lignes
de `si.lignes` sont dans l'un des états de `si.etats` :

```yaml
  - id: R09
    description: Ouverture simultanée des deux transversales
    si: { lignes: [L15, L16], etats: [consignee] }
    alors:
      - type: limitation
        gravite: critique
        lignes: [L08]
        valeur_mw: 90
        message: "Transit limité à 90 MW sur la dorsale GREGALE - BORA."
```

**Régler la réalimentation automatique** (`application.yaml`) :

```yaml
realimentation:
  propositions_max: 3        # chemins proposés (le premier est recommandé)
  longueur_defaut_km: 10     # longueur supposée d'une ligne sans longueur_km
```

Pour détecter les surcharges, renseignez une capacité en MW (`reseau.yaml`) : `capacite_mw`
sur un niveau de tension (valeur par défaut de ses lignes) ou sur une ligne (prioritaire). Sans
capacité, la surcharge reste « inconnue ».

**Ajouter un poste ou une ligne** (`reseau.yaml`) : ajoutez-le à la liste. La base est
resynchronisée au démarrage. Les coordonnées `x`, `y` sont celles du schéma (y vers le bas) ;
`etiquette` place le nom (`droite`, `gauche`, `haut`, `bas`) ; `via` ajoute des coudes au tracé ;
`reprise_mw` (par saison) alimente l'analyse du secours.

**Changer le fond de carte EDF** (`imports.yaml`, `reference_edf.fond_geographique`). Le
fichier GeoJSON est une `Feature` de type `Polygon` ou `MultiPolygon` en WGS84. Ses propriétés
`attribution` et `source` alimentent le crédit de la carte. Relancer l’import du classeur
projette le nouveau contour avec les postes et enregistre le résultat sous `reseau.fond_carte`.

**Désactiver une analyse** (`contraintes.yaml`) : `actif: false` sous `poste_en_antenne`,
`poste_hors_tension`, `contraintes_textuelles` ou `secours`.

**Adapter un format d'import** (`imports.yaml`) : voir [formats_import.md](formats_import.md).

**Changer une couleur de gravité** (`contraintes.yaml`, `gravites`) : la couleur est toujours
doublée d'une icône et d'un libellé dans l'interface. Pour les états, le motif de tirets assure
la lisibilité en noir et blanc et pour les personnes daltoniennes.
