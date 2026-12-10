# Réseau HTB Corse : visualisation dynamique et temporelle

Prototype réalisé pendant le hackathon EDF × Université de Corse (10 et 11 décembre 2026).
L'application montre l'état d'un réseau électrique HTB à une date et une heure données. Elle
permet de naviguer entre le passé (historique) et le futur (programme des travaux), de comparer
deux situations, de simuler des consignations et de repérer les risques **N-1**.

> **Données** : le dépôt ne contient que des données **fictives** : un réseau imaginaire de
> 12 postes et 16 lignes, avec des travaux, contraintes et transits inventés. Le classeur de
> référence fourni par EDF s'importe localement dans `prive/`, que git ignore (voir plus bas).

## Fonctionnalités

| Besoin | Où |
|---|---|
| État de chaque ligne à un instant (sous tension, consignée, état spécial) | `GET /api/etat?t=…` |
| Historique avant « maintenant », programme prévisionnel après | `backend/app/services/etat.py` |
| Comparaison de deux instants (lignes modifiées, contraintes apparues ou disparues) | `GET /api/diff` |
| Contraintes : règles métier, postes hors tension ou en antenne, textes importés | `config/contraintes.yaml` |
| **Analyse N-1** : lignes critiques et postes qu'elles couperaient | `risques_n1` dans `/api/etat` |
| **Simulation** : lignes mises hors service virtuellement, perte d'un second ouvrage | `POST /api/simulation` |
| **Secours** : consommation du poste coupé comparée à sa capacité de reprise | `secours` dans `/api/etat` |
| Sous-schéma unifilaire d'un poste | `GET /api/postes/{id}/schema` |
| Connexion par nom d'utilisateur et mot de passe, sans rôles | `/api/auth/login` |
| Transits, chronologie des travaux, fenêtres des contraintes d'une journée | `/api/transits`, `/api/evenements`… |
| Import des fichiers (CSV configurables, classeur EDF) | `scripts/`, `POST /api/import/{type}` |
| Paramétrage sans toucher au code | `config/*.yaml` |

La documentation interactive de l'API se trouve sur http://localhost:8000/api/docs une fois le serveur lancé.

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

## Déploiement avec Docker (serveur Linux)

```bash
export HTB_LOGIN_USERNAME="user"
export HTB_LOGIN_PASSWORD="1234"
export HTB_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up -d --build      # http://<serveur>:8000/ ; API documentée : /api/docs
```

L'image compile le front et l'embarque : l'API le sert à la racine. Au premier démarrage, la
base de démonstration est créée dans un volume. Le dossier `config/` est monté en lecture seule,
ce qui permet de modifier le paramétrage sans reconstruire l'image (relancer le service).
`user` / `1234` et le secret de session par défaut sont factices et réservés à la démonstration :
remplacez les trois valeurs avant tout déploiement accessible à d'autres personnes. Générez un
secret dédié et conservez-le secret et stable entre les redémarrages. L'API et sa documentation
exigent une session, sauf pour la connexion et le contrôle de santé. Définissez également
`HTB_JETON_IMPORT` pour protéger les imports.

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
| `scripts/importer_reference_edf.py classeur.xlsx` | importe le classeur EDF dans `prive/` (jamais versionné) |

Un fichier importé est contrôlé en entier. S'il contient une seule erreur, **rien** n'est
importé et toutes ses erreurs sont listées, ligne par ligne.

### Utiliser le classeur de référence EDF

Extrayez le fichier `reseau_et_contraintes_reference.xlsx` du ZIP EDF. L’import crée
la configuration et la base dans `prive/reference_edf/`, ignoré par git.

```bash
python scripts/importer_reference_edf.py chemin/vers/reseau_et_contraintes_reference.xlsx
# bash :
HTB_CONFIG_DIR=prive/reference_edf/config uvicorn backend.app.main:app --reload
# PowerShell :
$env:HTB_CONFIG_DIR="prive/reference_edf/config"; uvicorn backend.app.main:app --reload
```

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
