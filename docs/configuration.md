# Paramétrer l'application sans toucher au code

Tout le paramétrage se trouve dans `config/`. Les fichiers sont **validés au démarrage** : une
faute de frappe dans une clé, une ligne qui cite un poste inconnu ou une règle qui cite un état
inexistant empêchent le démarrage, avec un message qui indique le fichier et l'emplacement en
cause. Après une modification, relancez l'API (avec `--reload`, c'est automatique).

| Fichier | Contenu |
|---|---|
| `application.yaml` | base de données, fuseau horaire, horloge figée, CORS, limites d'import, exports |
| `reseau.yaml` | topologie : types de postes, niveaux de tension, postes, lignes, transformateurs, emplacements de simulation |
| `etats.yaml` | états possibles d'une ligne et leur style (couleur, motif de tirets) |
| `couches.yaml` | couches du schéma, ordre et visibilité initiale |
| `contraintes.yaml` | gravités, types, règles topologiques, textes importés, secours, règles de simulation, règles métier |
| `imports.yaml` | formats des fichiers importés (un adaptateur par format), classeur EDF |
| `opendata.yaml` (facultatif) | données ouvertes d'EDF Corse : fichiers téléchargés, lecture en direct (temps réel, eCorsicaWatt), couleurs des filières, style du réseau HTA |
| `couts.yaml` (facultatif) | estimation indicative du coût d'une nouvelle ligne : coûts au km par type et tension, mer, zones protégées, relief |

## Variables d'environnement

| Variable | Effet |
|---|---|
| `HTB_CONFIG_DIR` | dossier de configuration à utiliser à la place de `config/` |
| `HTB_CHEMIN_BASE` | chemin du fichier SQLite (prioritaire sur `application.yaml`) |
| `HTB_LOGIN_USERNAME` | nom d'utilisateur du compte de démonstration (`user` par défaut avec Docker Compose) |
| `HTB_LOGIN_PASSWORD` | mot de passe du compte de démonstration (`1234` par défaut avec Docker Compose) |
| `HTB_SESSION_SECRET` | secret de signature des sessions, au moins 32 octets (valeur factice par défaut avec Docker Compose) |
| `HTB_JETON_IMPORT` | si définie, les imports via l'API exigent l'en-tête `X-Jeton-Import` |

La démonstration utilise un seul compte, sans rôles ni création de compte. Le stockage des
identifiants peut être étendu à plusieurs utilisateurs si nécessaire. `user` / `1234` et le secret
par défaut de Docker Compose sont factices, à remplacer hors démonstration. Configurez les
variables d'authentification avant le démarrage. Générez un secret avec
`python -c 'import secrets; print(secrets.token_urlsafe(32))'` et conservez la même valeur lors
des redémarrages pour garder les sessions actives.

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

**Choisir les catastrophes naturelles simulables** (`contraintes.yaml › simulation › catastrophes`) :

```yaml
simulation:
  catastrophes:
    - id: feu_foret
      libelle: Feu de forêt
      couleur: "#d9480f"
      rayon_km_defaut: 10      # rayon proposé, borné par rayon_km_min et rayon_km_max
      rayon_km_min: 2
      rayon_km_max: 40
      touche_postes: true      # les postes de la zone sont hors service, avec leurs lignes
      touche_lignes: true      # les lignes dont le tracé traverse la zone aussi
      bande_littorale_km: null # ex. 3 : seuls les ouvrages à moins de 3 km du rivage
```

Sans cette liste, les quatre catastrophes par défaut sont proposées (inondation torrentielle,
feu de forêt, mouvement de terrain, risque littoral). Le rayon est en kilomètres : l'échelle du
schéma se déduit des postes qui ont des coordonnées GPS (sinon 0,15 km par unité).

**Régler la réalimentation automatique** (`application.yaml`) :

```yaml
realimentation:
  propositions_max: 3        # chemins proposés (le premier est recommandé)
  longueur_defaut_km: 10     # longueur supposée d'une ligne sans longueur_km
```

### Jauge de santé du réseau

La jauge de l'onglet Visualisation (score de 0 à 100) part de 100 et retire des points pour
chaque anomalie de la situation affichée ; tout se règle dans `application.yaml` :

```yaml
sante_reseau:
  penalite_poste_hors_tension: 25   # par poste hors tension
  penalite_risque_n1: 4             # par ligne critique (risque N-1)
  penalite_secours_insuffisant: 5   # par poste dont le secours est insuffisant
  penalite_ligne_indisponible: 1.5  # par ligne hors service
  seuil_bon: 80                     # score >= 80 : vert
  seuil_vigilance: 50               # score >= 50 : orange, en dessous : rouge
```

### Planification des travaux

L'onglet Simulation propose le créneau qui ajoute le moins de risques (mêmes pénalités que la
jauge de santé). Les bornes se règlent dans `application.yaml` :

```yaml
planification:
  horizon_max_jours: 90       # largeur maximale de la fenêtre de recherche
  duree_max_jours: 30         # durée maximale des travaux
  heure_echantillon: "12:00"  # chaque journée est évaluée à cette heure
  creneaux_max: 5             # créneaux proposés au plus
  lignes_max: 5               # lignes consignées ensemble, au plus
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

**Proposer des emplacements de nouveaux postes** (`reseau.yaml`, liste `emplacements`) :
`{ id: E09, nom: MON VILLAGE, x: 500, y: 700, population: 300 }`. En simulation, l'outil
« ajouter un poste » les affiche en transparence, avec une barre de recherche par nom ; un clic
y crée un poste virtuel. Pour le classeur EDF, ce sont les **360 communes de Corse**
(open data INSEE / IGN, `config/geographie/villages_corse.geojson`), téléchargées par
`python scripts/telecharger_communes.py` depuis l'API Géo (geo.api.gouv.fr) et citées par
`imports.yaml › reference_edf.emplacements_geographiques`. L'import du classeur les projette
comme les postes (identifiant `C` + code INSEE ; une commune homonyme d'un poste est ignorée).

**Règle « ne pas isoler une source »** (`contraintes.yaml`, section `simulation`) :
`interdire_isolement_source: false` la désactive ; `message_source_isolee` est le texte du
refus (`{id}`, `{nom}`). Une source est un poste dont le type a `est_source: true`.

**Régler l'estimation du coût d'une ligne** (`couts.yaml`) : coûts au km par type de liaison
et par tension (`types_liaison`, la première est proposée par défaut), coût du câble
sous-marin (`mer`), surcoûts des zones protégées (`zones` : chaque catégorie regroupe des
« natures » de la couche IGN et donne un multiplicateur par type de liaison), classes de relief
(`relief.classes`, selon le dénivelé cumulé par km) et coefficient de détour. Les valeurs du
dépôt sont des **ordres de grandeur** à remplacer par des valeurs validées par EDF. Les zones
protégées se mettent à jour avec `python scripts/telecharger_zones_protegees.py` ;
`relief.actif: false` évite tout appel à l'API altimétrique de l'IGN (travail hors connexion).

**Mettre à jour le relief et la photographie aérienne de la vue 3D** :
`python scripts/telecharger_relief_corse.py` interroge l'API altimétrique et le service WMS de
la Géoplateforme IGN (≈ 1 minute) et écrit `data/opendata/relief_corse.json` (grille d'altitudes)
et `data/opendata/ortho_corse.jpg` (orthophoto), sur la même emprise ; `--pas` règle la finesse
de la grille. Leurs chemins sont dans `opendata.yaml › fichiers` (`relief`, `orthophoto`). Le
relief n'apparaît que pour un réseau importé avec des GPS (projection mémorisée à l'import).

**Mettre à jour l'open data d'EDF Corse** : `python scripts/telecharger_opendata_corse.py`
(consommation par commune, production horaire et annuelle, CO2, registre des installations,
réseau HTA) écrit dans `data/opendata/` ; relancer ensuite l'import du classeur pour que les
communes reçoivent leur consommation. `opendata.yaml › temps_reel.actif: false` coupe la lecture
en direct de la production temps réel et du signal eCorsicaWatt (travail hors connexion).

**Désactiver une analyse** (`contraintes.yaml`) : `actif: false` sous `poste_en_antenne`,
`poste_hors_tension`, `contraintes_textuelles` ou `secours`.

**Adapter un format d'import** (`imports.yaml`) : voir [formats_import.md](formats_import.md).

**Changer une couleur de gravité** (`contraintes.yaml`, `gravites`) : la couleur est toujours
doublée d'une icône et d'un libellé dans l'interface. Pour les états, le motif de tirets assure
la lisibilité en noir et blanc et pour les personnes daltoniennes.
