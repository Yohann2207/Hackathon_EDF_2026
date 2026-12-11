# Réseau HTB Corse : visualisation dynamique et temporelle

Prototype réalisé pendant le hackathon EDF × Université de Corse (10 et 11 décembre 2026).
L'application montre l'état d'un réseau électrique HTB à une date et une heure données. Elle
permet de naviguer entre le passé (historique) et le futur (programme des travaux), de comparer
deux situations, de simuler des consignations et de repérer les risques **N-1**.

> **Données** : le classeur de référence EDF, sa configuration et la base importée sont dans
> `prive/`. Le jeu fictif de démonstration est dans `data/demo/`.

## Fonctionnalités

| Besoin | Où |
|---|---|
| État de chaque ligne à un instant (sous tension, consignée, état spécial) | `GET /api/etat?t=…` |
| Historique avant « maintenant », programme prévisionnel après | `backend/app/services/etat.py` |
| Comparaison de deux instants (lignes modifiées, contraintes apparues ou disparues), avec **résumé Word** téléchargeable | `GET /api/diff`, `GET /api/export/comparaison` |
| Contraintes : règles métier, postes hors tension ou en antenne, textes importés | `config/contraintes.yaml` |
| **Analyse N-1** : lignes critiques et postes qu'elles couperaient | `risques_n1` dans `/api/etat` |
| **Simulation interactive** sur la carte : couper une ligne, tirer une ligne, créer un poste sur l'une des 360 communes de Corse (recherche par nom, open data INSEE / IGN), annuler / rétablir ; refus d'isoler une source | `POST /api/simulation` |
| **Open data EDF Corse** : production par filière à l'instant (temps réel, horaire ou profil de référence), signal eCorsicaWatt, bilan annuel et CO2, couches « réseau HTA » et « production installée », consommation des communes pour les postes posés | `GET /api/systeme`, `/api/opendata/…`, `scripts/telecharger_opendata_corse.py` |
| **Coût estimé d'une nouvelle ligne** : aérienne ou souterraine, longueur, mer, zones protégées (IGN BD TOPO) et relief (API altimétrique IGN) | `POST /api/simulation` › `estimations`, `config/couts.yaml` |
| **Simulations sauvegardées** : enregistrer une simulation, puis la comparer côte à côte avec la situation réelle | `/api/scenarios` |
| **Visualisation** : consommations par poste, mesures simulées par ligne et chronologie des événements | Onglet **Visualisation**, `GET /api/visualisation` |
| **Catastrophes naturelles** : inondation torrentielle, feu de forêt, mouvement de terrain, risque littoral (zone posée sur la carte, ouvrages touchés mis hors service) | Onglet **Simulation**, outil 🌪, `lignes_sinistrees` de `POST /api/simulation` |
| **Réalimentation** : chemin automatique pour remettre un poste hors tension (lignes à fermer, manœuvres, contraintes, surcharges) | Panneau **Réalimentation**, `POST /api/realimentation` |
| **Vue 3D de la Corse** : relief et photographie aérienne IGN, postes lumineux (alerte rouge, sources orange, postes bleus), lignes parcourues dans le sens du courant ; situation réelle ou simulation sauvegardée | Onglet **Exploration › Vue 3D de la Corse**, `GET /api/carte3d` |
| **Planification de travaux** : meilleur créneau pour consigner des lignes (celui qui ajoute le moins de risques) | Onglet **Simulation › Planifier des travaux**, `POST /api/planification` |
| **Secours** : consommation du poste coupé comparée à sa capacité de reprise | `secours` dans `/api/etat` |
| Sous-schéma unifilaire d'un poste | `GET /api/postes/{id}/schema` |
| Connexion par nom d'utilisateur et mot de passe, sans rôles | `/api/auth/login` |
| Transits, chronologie des travaux, fenêtres des contraintes d'une journée | `/api/transits`, `/api/evenements`… |
| Import des fichiers (CSV configurables, classeur EDF) | `scripts/`, `POST /api/import/{type}` |
| Paramétrage sans toucher au code | `config/*.yaml` |

La documentation interactive de l'API se trouve sur http://localhost:8000/api/docs une fois le serveur lancé.

L’onglet **Visualisation** filtre les données par poste, ligne, période et type d’événement.
Le curseur horaire sélectionne la semaine ISO du profil de consommation et l’instant des
mesures simulées. Les courbes et le graphique des événements suivent le même curseur.
Cliquez dans une courbe ou sur une colonne d’événements pour changer d’instant.
Le graphique indique les débuts d’événements par intervalle et le nombre actif au curseur.
Les consignations correspondent aux travaux qui chevauchent la période.
Le classeur EDF ne renseigne pas les motifs des indisponibilités historiques. Le tableau de
bord affiche ces indisponibilités et laisse le compteur d’incidents indéterminé.

### Interface

L’interface reprend les couleurs d’EDF : bleu du logo, bleu nuit et orange. Les jetons de
couleur, de rayon et d’ombre sont dans `frontend/src/styles/global.css`. Un thème sombre est
disponible dans le menu **☰**.

- **Carte** : mer et côte ombrée, lignes bordées d’un liseré clair, symboles et noms de
  taille constante quel que soit le zoom. Un trait relie un nom placé loin de son poste.
- **Survol et clic** : le survol d’une ligne ou d’un poste affiche une info-bulle (état,
  tension, transit, alerte). Un clic ouvre sa fiche détaillée.
- **Animations** : les flux de transit avancent dans le sens du courant, plus vite quand le
  transit est fort. Le halo des lignes critiques N-1 pulse. Une ligne dont l’état change
  (lecture du temps, simulation) s’illumine brièvement.
- **Repères sur la carte** : en bas, l’échelle en km, le nord et les commandes de zoom
  (avant, arrière, recentrer, plein cadre).
- **Outils de simulation** : la barre posée sur la carte démarre sur l’outil de sélection.
  Le nom de chaque outil s’affiche au survol.
- **Voir sur la carte** : un clic sur une ligne critique, un poste hors tension ou une
  contrainte du panneau de droite recentre la carte sur l’ouvrage et ouvre sa fiche.
- **Frise** : elle n’apparaît que dans l’onglet Exploration, en version compacte. Le bouton
  ⌃ replie sa piste pour agrandir la carte, et le navigateur mémorise ce choix. En
  Comparaison et en Simulation, la carte prend toute la hauteur et l’instant se choisit dans
  le panneau de droite : instants A et B, ou instant simulé.
- **Raccourcis clavier** (onglet Exploration) : ← / → pour une heure, Maj + ← / → pour un
  jour, Espace pour la lecture. La touche **?** affiche la liste complète.

La couleur des lignes en service vient de `config/etats.yaml`, comme celle des autres états.
Elle vaut le bleu EDF `#07387a`.

## Démarrage rapide (sans Docker)

Prérequis : Python 3.11 ou plus récent. Pour le front : Node.js 20 ou plus récent.

```bash
# 1. Dépendances Python (dans un environnement virtuel de préférence)
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt

# 2. Base de démonstration : schéma, réseau fictif, historique, travaux, transits, consommations
python scripts/preparer_demo.py

# 3. API (http://localhost:8000/api/docs)
export HTB_LOGIN_USERNAME="user"
export HTB_LOGIN_PASSWORD="1234"
export HTB_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn backend.app.main:app --reload

# 4. Front, dans un autre terminal (http://localhost:5173)
cd frontend && npm install && npm run dev
```

Toutes les commandes se lancent **depuis la racine du dépôt**. Les scripts acceptent aussi la
forme `python -m scripts.preparer_demo`.

## Lancement local avec Docker

Déposez le fichier fourni par EDF dans `prive/sources/reseau_et_contraintes_reference.xlsx`
et lancez Compose depuis la racine du dépôt.

```bash
export HTB_LOGIN_USERNAME="user"
export HTB_LOGIN_PASSWORD="1234"
export HTB_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up -d --build
```

Le conteneur compile le front à la construction et importe le classeur au premier démarrage.
Il conserve la configuration et la base EDF dans `prive/reference_edf/` pour les prochains
lancements. Ouvrez [la carte sur localhost:8011](http://127.0.0.1:8011/).

`user` / `1234` et le secret de session par défaut sont factices et réservés à la démonstration :
remplacez-les avant tout déploiement accessible à d'autres personnes. L'API et sa documentation
exigent une session, sauf pour la connexion et le contrôle de santé. Définissez également
`HTB_JETON_IMPORT` pour protéger les imports.

### Utilisation hors connexion

Sur l’ordinateur qui héberge le projet, Docker Desktop et l’image déjà construite suffisent
pour relancer l’application sans Internet.

```powershell
docker compose up -d --no-build
```

Le serveur local donne accès à toutes les fonctions, y compris les simulations, les imports
et le rapport Word. Ouvrez [la carte sur localhost:8011](http://127.0.0.1:8011/).

Pour consulter le réseau **quand le serveur est éteint ou inaccessible**, connectez-vous
une première fois depuis le navigateur à utiliser. Dans le menu **☰**, ouvrez
**Préparer hors connexion**, choisissez une phrase de passe et attendez la confirmation
d’enregistrement. La copie chiffrée reste dans ce navigateur. En cas de coupure, ouvrez la
même adresse et utilisez la phrase de passe si le navigateur vous demande de déverrouiller la copie.

La copie permet de consulter la carte, la frise, les transits, la comparaison, les sous-schémas
et le tableau de bord sur les années sauvegardées, ainsi que d’exporter la carte en SVG et PNG.
Le menu permet de remplacer ou d’effacer la copie. Le bouton **Déconnexion** l’efface.
Sur un autre appareil, la préparation exige que la version compilée soit servie en HTTPS.

## Scripts

| Script | Rôle |
|---|---|
| `scripts/init_db.py [--reinitialiser]` | crée ou met à jour la base SQLite et y recopie `reseau.yaml` |
| `scripts/generer_demo.py [--reference AAAA-MM-JJ] [--graine N]` | génère le jeu de démonstration fictif dans `data/demo/` |
| `scripts/preparer_demo.py [--regenerer]` | base de démonstration complète en une commande |
| `scripts/import_historique.py fichier.csv` | importe l'historique des états de lignes (complète la base) |
| `scripts/import_travaux.py fichier.csv` | importe le programme de travaux (remplace le précédent) |
| `scripts/import_transits.py fichier.csv` | importe des transits |
| `scripts/import_consommations.py fichier.csv` | importe les consommations hebdomadaires des postes |
| `scripts/importer_reference_edf.py classeur.xlsx` | importe le classeur EDF dans `prive/` |

Un fichier importé est contrôlé en entier. S'il contient une seule erreur, **rien** n'est
importé et toutes ses erreurs sont listées, ligne par ligne.

### Utiliser le classeur de référence EDF

Pour préparer la base manuellement, par exemple pour un lancement sans Docker, installez les
dépendances Python du projet et importez le classeur depuis la racine du dépôt. Cette commande
permet aussi de régénérer une ancienne configuration EDF.

```bash
python scripts/importer_reference_edf.py chemin/vers/reseau_et_contraintes_reference.xlsx
```

L’import crée la configuration et la base SQLite dans `prive/reference_edf/`.
Pour Docker, suivez le [lancement local avec Docker](#lancement-local-avec-docker).
Sans Docker, lancez `python -m uvicorn backend.app.main:app --port 8010`
et ouvrez [localhost:8010](http://127.0.0.1:8010/).

Le fond de carte utilise le contour **IGN Admin Express**, diffusé par data.gouv.fr en version
2026 généralisée à 100 m. Les postes sont projetés à partir des coordonnées du classeur. Les
liaisons sont schématiques. Un ouvrage sans coordonnées reste consultable dans la topologie,
sans tracé sur la carte. Le contour est inclus dans les exports SVG et PNG du navigateur.
[Source et licence du contour](https://www.data.gouv.fr/datasets/contours-administratifs).

La frise distingue les disponibilités historiques de **2025** et les prévisions de **2027**.
En dehors des plages renseignées, la carte affiche la topologie avec des états inconnus. Le
classeur ne liste pas les sources d’alimentation. Pour activer l’analyse N-1, ajoutez à la commande
d’import `--sources` suivi des identifiants confirmés, séparés par des virgules. L’option
`--sources auto` utilise une hypothèse basée sur la matrice des consommations.

## Tests et qualité

```bash
pytest              # 115 tests (ceux de l'API nécessitent httpx, inclus dans requirements-dev.txt)
ruff check .        # analyse statique
black --check .     # formatage

cd frontend
npm run check       # vérification des types (svelte-check)
npm run lint        # ESLint
npm run format      # Prettier
npm run build       # compilation dans frontend/dist (servi ensuite par l'API)
```

## Organisation du dépôt

```
config/            paramétrage YAML (réseau, états, couches, contraintes, imports, application)
data/demo/         jeu de données de démonstration fictif (CSV)
scripts/           création de la base, imports, génération du jeu de démo
backend/app/
  api/             routes FastAPI (une par thème), dépendances, sécurité
  services/        logique métier : état à t, contraintes, N-1, secours, simulation, diff…
  imports/         lecteurs de fichiers (CSV configurable, xlsx) et conversion
  db/              schéma SQLite et requêtes
  models/          modèles Pydantic : configuration, objets métier, API
frontend/          application web (Svelte + D3)
tests/             tests pytest
docs/              architecture, API, configuration, formats d'import, limites
```

## Documentation

- [Architecture](docs/architecture.md) : composants, flux de données, modèle de données
- [API](docs/api.md) : routes et exemples de réponses
- [Configuration](docs/configuration.md) : paramétrer l'application sans toucher au code
- [Formats d'import](docs/formats_import.md) : fichiers CSV et classeur EDF
- [Limites du prototype](docs/limites.md)

## Équipe

Hackathon EDF 2026 : 4 étudiants du master informatique de l'Université de Corse.
