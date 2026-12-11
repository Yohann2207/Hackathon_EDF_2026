# Contexte projet – Hackathon EDF : Réseau HTB Corse

> Ce fichier présente le projet à un assistant IA (Claude Code). Lis-le en entier avant toute action.
> Place-le à la racine du dépôt sous le nom `CLAUDE.md` pour qu'il soit chargé automatiquement.

## 1. Le cadre

- **Événement** : hackathon de **2 jours** (jeudi 10 et vendredi 11 décembre 2026), organisé avec **EDF**.
- **Équipe** : 4 étudiants en master d'informatique.
- **Fin du hackathon** : présentation de la solution devant un jury EDF (démo de 5 minutes).
- **Temps disponible** : très court. Il faut toujours privilégier un prototype qui **marche** et un code **propre et documenté** plutôt que l'accumulation de fonctionnalités.

## 2. Le sujet officiel

**« Réseau HTB Corse : visualisation dynamique et temporelle »**

Concevoir un **prototype d'application web** qui permet de **visualiser l'état du réseau HTB (Très Haute Tension) corse à une date et une heure données**. L'utilisateur doit pouvoir :

- **naviguer entre les situations historiques et les situations prévisionnelles** ;
- **comparer rapidement deux états du réseau**.

### Détails de la problématique

- **Plusieurs couches** peuvent être affichées ou masquées :
  - de base : les **lignes**, les **postes électriques** et leurs **noms** ;
  - en option : les **transformateurs** ;
  - plus tard : les **transits** sur les lignes, qui viennent d'une **autre base de données**.
- **États possibles d'une ligne** :
  - **sous tension** ;
  - **consignée pour travaux** (= « ouverte ») ;
  - **état spécial** (état dégradé ou annotations visibles).
- **Source des données** :
  - **état passé** : une **base de données** contient l'historique de l'état de chaque ligne ;
  - **état futur** : importé depuis un **fichier d'export** qui décrit le **programme prévisionnel des travaux**.
- **Impacts** : quand une ligne est « ouverte », cela crée des **impacts sur le réseau** (limitations, autres contraintes). Il faut :
  - afficher ces contraintes **dynamiquement**, avec des **popups** ;
  - afficher les **sous-schémas graphiques des postes** concernés.
- **Exports** :
  - exporter le schéma dans **différents formats graphiques**, vectoriels (SVG) ou non (PNG, éventuellement PDF) ;
  - générer un **document de type Word** qui contient le **schéma du réseau pour un jour donné**, les **contraintes** (le contenu des popups) et les **schémas associés**.

### Mots-clés donnés par EDF

**RÉSEAU · UX · SVG · WEB APP**

→ La représentation principale attendue est un **schéma réseau en SVG** (postes reliés par des lignes), pas forcément une carte géographique.

## 3. Rendus attendus (obligatoires)

1. Une **application légère de type web app**, utilisable **en local** ou **déployable sur un serveur Linux**. Pas d'appli mobile : format **écran de PC**.
2. Les **formats de sortie** listés plus haut (SVG, PNG/PDF, Word).
3. Un **paramétrage personnalisable et évolutif, sans modification du code source** (fichiers de configuration).
4. Le **code sur un dépôt git**, avec une **documentation technique complète**.
   ⚠️ Le dépôt ne doit contenir **que des données anonymisées** : noms de lignes et de postes fictifs, contraintes inventées, etc. Aucune donnée réelle d'EDF.
5. Les **scripts** de paramétrage, de **création de la base** et d'**import des données**, plus un **jeu de données de démonstration anonymisé**.
6. Une **démonstration de 5 minutes**, un **README d'installation**, un **schéma d'architecture** et une **liste claire des limites du prototype**.

## 4. Grille de notation (classement par importance, 1 = le plus important)

| Rang | Critère |
|---|---|
| **1** | **D. Structuration et clarté du code** (réutilisation future : framework, documentation, commentaires) |
| **2** | **J. Réponse complète au cahier des charges** |
| **3** | **H. Niveau d'avancement du prototype** (démo fonctionnelle) |
| **4** | **C. Expérience utilisateur** (ergonomie, design, fluidité, originalité) |
| 5 | A. Réflexion sur l'application et scénarios d'usage |
| 5 | G. Sécurisation de l'application |
| 7 | I. Utilisation et valorisation des données du portail **open data Corsica** et de l'open data en général |
| 8 | B. Nouvelles fonctionnalités |
| 9 | E. Intégration dans un écosystème (avec un descriptif détaillé de cet écosystème) |
| 10 | F. Mobilité (responsive, hors connexion…) |

**Conséquences pour toi (assistant)** :

- Le code doit être **propre, modulaire, typé, commenté et documenté**. C'est le critère n°1.
- Il faut **couvrir tout le cahier des charges** avant d'ajouter des fonctionnalités en plus.
- L'**IA ou le MCP** (voir §9) est un **bonus de faible priorité**, à ne faire qu'à la fin si tout le reste est solide.
- Pas de travail sur le mobile ou le responsive avancé (critère classé dernier).

## 5. Stack technique retenue (proposition, à valider avec l'équipe)

- **Backend** : Python 3.11+, **FastAPI**, **SQLite** (un seul fichier, aucune installation), SQLAlchemy ou sqlite3, Pydantic.
- **Front** : **Svelte** (ou React) + **D3.js** pour le rendu SVG du schéma. Vite comme outil de build.
- **Exports** :
  - SVG : sérialisation directe du DOM SVG ;
  - PNG/PDF : `cairosvg` côté serveur, ou canvas côté client ;
  - Word : `python-docx` (schéma en image + tableau des contraintes + sous-schémas des postes).
- **Configuration** : fichiers **YAML**, validés par Pydantic au démarrage.
- **Déploiement** : **Docker + docker-compose** pour le serveur Linux, et un lancement local simple sans Docker.
- **Qualité** : `ruff` + `black` (Python), `eslint` + `prettier` (JS), quelques tests `pytest` sur la logique métier.

## 6. Architecture cible

```
projet/
├── CLAUDE.md                  # ce fichier
├── README.md                  # installation + utilisation
├── docs/
│   ├── architecture.md        # schéma d'architecture (Mermaid)
│   ├── limites.md             # limites du prototype
│   └── configuration.md       # comment paramétrer sans toucher au code
├── config/
│   ├── reseau.yaml            # topologie : postes, lignes, transformateurs, positions sur le schéma
│   ├── etats.yaml             # états possibles et leur style (couleur, pointillés…)
│   ├── contraintes.yaml       # règles « ligne X ouverte → contraintes/impacts »
│   └── couches.yaml           # couches disponibles et visibilité par défaut
├── data/
│   └── demo/                  # jeu de données ANONYMISÉ (historique + export travaux + transits)
├── scripts/
│   ├── init_db.py             # crée la base SQLite
│   ├── import_historique.py   # importe l'historique des états de lignes
│   ├── import_travaux.py      # importe le fichier d'export du programme de travaux
│   ├── import_transits.py     # importe les transits (autre base)
│   └── generer_demo.py        # génère le jeu de données anonymisé
├── backend/
│   └── app/
│       ├── main.py
│       ├── api/               # routes FastAPI
│       ├── services/          # logique métier (état à t, diff, contraintes, exports)
│       ├── models/            # schémas Pydantic + tables
│       └── config_loader.py
├── frontend/
│   └── src/
│       ├── components/        # Schema.svelte, Timeline, LayerPanel, ComparePanel, Popup…
│       ├── lib/               # appels API, rendu D3
│       └── styles/
├── tests/
└── docker-compose.yml
```

## 7. Modèle de données (proposition)

```sql
postes(id TEXT PK, nom TEXT, x REAL, y REAL, type TEXT, tension_kv INTEGER)
lignes(id TEXT PK, nom TEXT, poste_a TEXT FK, poste_b TEXT FK, tension_kv INTEGER)
transformateurs(id TEXT PK, poste_id TEXT FK, nom TEXT, puissance_mva REAL)

-- Historique ET prévisionnel dans la même table, distingués par la colonne source
etats_lignes(
  id INTEGER PK,
  ligne_id TEXT FK,
  debut DATETIME,
  fin DATETIME NULL,
  etat TEXT,               -- 'sous_tension' | 'consignee' | 'special'
  annotation TEXT NULL,
  source TEXT              -- 'historique' | 'previsionnel'
)

transits(ligne_id TEXT FK, horodatage DATETIME, valeur_mw REAL)
```

**Logique centrale** :

- **État du réseau à l'instant t** : pour chaque ligne, on prend la période de `etats_lignes` qui contient t. Si aucune période ne correspond, on retient l'état par défaut défini dans la config.
  Le passé et le futur passent par la même fonction.
- **Comparaison** : `diff(t1, t2)` renvoie la liste des lignes dont l'état a changé (avant → après), plus les contraintes qui apparaissent ou disparaissent.
- **Contraintes** : calculées à partir de `contraintes.yaml` et de l'état à t (ex. : si L07 est consignée → limitation de X MW sur L03 + poste P04 en antenne).

## 8. API REST (proposition)

```
GET  /api/reseau                      → topologie (postes, lignes, transformateurs)
GET  /api/etat?t=ISO8601              → état de chaque ligne à t + contraintes actives
GET  /api/diff?t1=...&t2=...          → différences entre deux états
GET  /api/transits?t=ISO8601          → transits à t
GET  /api/postes/{id}/schema          → sous-schéma d'un poste
GET  /api/export/svg?t=...            → schéma SVG
GET  /api/export/png?t=...
GET  /api/export/docx?jour=YYYY-MM-DD → rapport Word
POST /api/import/travaux              → upload du fichier d'export des travaux
```

## 9. Fonctionnalités de l'interface

- **Schéma SVG** du réseau : zoom et déplacement, couleur et style selon l'état de chaque ligne, légende.
- **Panneau des couches** : lignes, postes, noms, transformateurs, transits (cases à cocher).
- **Frise temporelle** : sélecteur de date et d'heure, curseur, boutons ± 1 h / ± 1 jour, marqueur « maintenant » qui sépare l'historique du prévisionnel (couleurs différentes).
- **Mode comparaison** : deux dates choisies, puis soit deux schémas côte à côte, soit un schéma unique qui met en évidence les changements, avec la liste des différences.
- **Popups** au survol ou au clic sur une ligne ou un poste : état, annotation, contraintes, lien vers le sous-schéma du poste.
- **Export** : boutons SVG, PNG et Word.
- **Import** : upload du fichier d'export des travaux.

### Bonus (seulement si tout le reste est terminé)

- **Couche open data** venant du portail **opendata-corse.edf.fr** (ex. : position des postes sources, production par filière, signal eCorsicaWatt). Cela vaut des points sur le critère I.
- **IA** : un serveur **MCP** (FastMCP) qui expose les mêmes services (`etat_reseau(t)`, `comparer(t1, t2)`, `travaux_entre(d1, d2)`, `contraintes_actives(t)`) pour qu'un assistant IA pilote l'appli ou réponde à des questions en langage naturel.
  ⚠️ Pas d'envoi de vraies données EDF à une API d'IA dans le cloud. La démo IA se fait uniquement sur les données anonymisées.

## 10. Organisation de l'équipe (4 personnes)

| Rôle | Responsabilités |
|---|---|
| **P1 – Données / backend** | modèle SQL, scripts d'init et d'import, services « état à t » et « diff », API |
| **P2 – Schéma SVG** | rendu D3, couches, styles d'état, popups, sous-schémas des postes |
| **P3 – Navigation / UX** | frise temporelle, mode comparaison, ergonomie générale, design |
| **P4 – Exports / livrables** | exports SVG/PNG/Word, jeu de données anonymisé, README, architecture, limites, pitch |

## 11. Planning

- **J1 matin** : figer **le contrat** (format des fichiers de config, schéma SQL, routes API + exemples JSON), générer le jeu de données de démo, mettre en place le squelette du dépôt.
- **J1 après-midi** : fonctionnalités cœur (état à t, schéma SVG, frise temporelle, import des travaux).
- **J2 matin** : comparaison, contraintes et popups, transits, exports.
- **J2 midi** : **gel des fonctionnalités**.
- **J2 après-midi** : documentation, nettoyage du code, enregistrement d'une démo de secours, répétition du pitch.

## 12. Points encore inconnus (à confirmer auprès des coaches EDF)

- Le format exact de la base historique et du fichier d'export des travaux (CSV ? Excel ? colonnes ?).
- Les règles « ligne ouverte → contraintes » : fournies, ou à inventer ?
- Les positions des postes sur le schéma : fournies, ou à dessiner nous-mêmes ?
- Le format de la base des transits.

→ En attendant, **concevoir les imports de façon modulaire** (un adaptateur par format) et travailler sur le **jeu de données fictif**.

## 13. Règles de travail pour toi (Claude Code)

- **Avant de coder une grosse brique**, propose un plan court et attends ma validation.
- **Ne jamais** inventer ni committer de données réelles : tout ce qui est dans `data/` doit être fictif (postes `P01…`, lignes `L01…` ou noms inventés).
- Code **lisible d'abord** : fonctions courtes, noms explicites en français ou en anglais (mais cohérents), docstrings, typage.
- Chaque nouveau paramètre va dans la **config YAML**, jamais en dur dans le code.
- Tiens **à jour** `README.md`, `docs/architecture.md` et `docs/limites.md` au fil de l'eau.
- Commits petits et clairs. Pas de push sans que je le demande.
- Pour toute question d'arbitrage (fonctionnalité vs temps), rappelle-toi l'ordre : **code propre > cahier des charges complet > démo qui marche > UX > le reste**.

## 0. ÉTAT ACTUEL DU PROJET (mis à jour le 11/12/2026, version finale) — À LIRE EN PREMIER

**Les §1 à §14 sont le contexte d'origine. Ce §0 fait foi en cas de contradiction.**

### Où en est le code
- Version finale sur **`baptiste_test`**, qui contient le travail de toutes les branches (Yohann, Alex, Manon, `integration`, `socle-projet`) ; elle doit devenir **`main`**.
- Qualité vérifiée : **221 tests pytest** OK, ruff + black propres, `svelte-check` 0 erreur, ESLint + Prettier propres, `npm run build` OK ; les 26 routes de l'API répondent sur le profil démo et sur le profil EDF.
- Fonctionnalités : schéma/carte SVG, frise, comparaison, simulation interactive (coupures, lignes et postes ajoutés, catastrophes, règle « ne pas isoler une source », annuler/rétablir), simulations sauvegardées, réalimentation automatique, planification des travaux, secours HTA, coût estimé d'une ligne (open data IGN), open data EDF Corse (production, eCorsicaWatt, réseau HTA, consommations), **vue 3D** (three.js, relief et orthophoto IGN), exports SVG/PNG/PDF/Word, connexion, accessibilité, responsive et hors connexion.
- Environnements installés (avec accord) : `.venv/` (requirements-dev) et `frontend/node_modules` (dont three.js). **Demander avant toute nouvelle dépendance.**
- **Points ouverts** : `prive/` (classeur EDF réel et base générée) est encore suivi par git et présent dans l'historique ; les polices Frutiger (commerciales) sont versionnées dans `frontend/public/fonts`.

### Lancer
```bash
.venv/Scripts/python scripts/preparer_demo.py --regenerer   # base de démo recalée sur aujourd'hui
.venv/Scripts/python -m uvicorn backend.app.main:app --reload  # API + front compilé sur http://localhost:8000
cd frontend && npm run dev                                   # front en dev (http://localhost:5173, proxy /api)
```
Doc API interactive : `/api/docs`. Docker : `docker compose up -d --build` (non testé).

### Ce qui existe (écarts au plan d'origine compris)
- **Config** : 6 YAML (`application`, `reseau`, `etats`, `couches`, `contraintes`, `imports`) validés par Pydantic, références croisées contrôlées. Réseau fictif : 12 postes (noms de vents : TRAMONTANE, GREGALE…), 16 lignes L01–L16.
- **Règle temporelle** : `t <= maintenant` → historique seul ; `t > maintenant` → prévisionnel seul ; sinon état par défaut. `maintenant_fige` dans `application.yaml` pour une démo reproductible.
- **Analyse N-1** (`services/analyse_n1.py`, `topologie.py`) : postes hors tension, postes en antenne, **lignes critiques + postes qu'elles couperaient** (ponts de Tarjan + source virtuelle).
- **Secours** : consommation hebdo du poste vs `reprise_mw` (hiver/été) dans `reseau.yaml` → déficit en MW.
- **Contraintes** : règles YAML + topologie + textes importés + secours insuffisant.
- **Simulation** : `POST /api/simulation` (lignes hors service / remises en service virtuelles, 2e défaillance). Front : mode Simulation = clic sur une ligne.
- **API** : `/api/sante, config, reseau, etat, diff, transits, evenements, contraintes/fenetres, postes/{id}/schema, simulation, import/{type}, imports, export/{svg,png,pdf}, export/docx`.
- **Exports serveur** (matplotlib + python-docx) : schéma SVG/PNG/PDF, rapport Word d'une journée. Front : export SVG/PNG côté navigateur.
- **Front** Svelte 5 (runes) + TS + d3-zoom : schéma, frise temporelle (repères de travaux, ±1 h/±1 j, maintenant), modes exploration/comparaison/simulation, popups, sous-schéma de poste, alertes, import.
- **Docs** : `README.md`, `docs/architecture.md` (Mermaid), `api.md`, `configuration.md`, `formats_import.md`, `limites.md`, `data/demo/LISEZMOI.md` (scénarios de démo à J±n).

### Documents EDF reçus (le zip + le docx à la racine, IGNORÉS par git)
- La **notice détaillée** (dans le zip) change les priorités : **prioritaire** = réseau sur carte, consignation virtuelle, **détection des risques N-1 (« cœur du défi »)**, alertes. **Bonus** = voyage dans le temps, consommations, capacités de reprise, rapports. Le jury notera aussi le cahier des charges (navigation passé/futur, exports) : les deux sont couverts.
- Classeur `reseau_et_contraintes_reference.xlsx` (36 postes GPS, 48 lignes `PosteA-PosteB[_A|_B]`, dispo horaire 2025 / 2027, événements prévus, transits 2025, textes de contraintes, consommations hebdo + reprise N-2). Import : `python scripts/importer_reference_edf.py <xlsx>` → config + base dans **`prive/`** (ignoré par git), puis lancer l'API avec `HTB_CONFIG_DIR=prive/reference_edf/config`.
- ⚠️ **Le classeur n'est pas totalement anonymisé** (un nom de poste réel, coordonnées GPS réelles) : ne JAMAIS versionner ni citer ces éléments dans le dépôt ou la doc (un push a déjà été bloqué pour ça). Le cahier des charges contient aussi des coordonnées personnelles.
- Les **postes sources** ne sont pas dans les données : hypothèse par défaut (postes absents de la matrice des consommations), **à confirmer auprès des coaches EDF** ou fixer via `--sources`.

### Prochaines étapes conseillées (J2)
1. Ouvrir l'appli dans un navigateur et dérouler les scénarios de `data/demo/LISEZMOI.md` ; corriger les bugs d'interface.
2. Merger `socle-projet` dans `main` pour que toute l'équipe parte de la même base.
3. Faire valider par EDF les postes sources du classeur ; tester l'appli sur `prive/`.
4. Démo de secours enregistrée + répétition du pitch (5 min).
5. Bonus éventuels (faible priorité) : vrai contour de la Corse en open data comme fond de carte, serveur MCP.

### Conventions établies
- Code et identifiants **en français** (exceptions `Erreur…`, règle ruff N818 désactivée), lignes ≤ 100 caractères.
- Tout lancement depuis la **racine du dépôt** ; scripts aussi via `python -m scripts.xxx`.
- Dates : heure locale **sans fuseau**, format `AAAA-MM-JJTHH:MM[:SS]`.
- Le front ne code rien en dur : couleurs, couches, états viennent de `GET /api/config`.
- Push autorisé sur `socle-projet` à la demande de l'utilisateur ; commits petits avec le trailer `Co-Authored-By`.

## 14. Première tâche suggérée (FAITE — voir §0)

1. Créer le squelette du dépôt (arborescence §6, README minimal, `.gitignore`, config des linters).
2. Écrire `config/reseau.yaml` avec un réseau **fictif** d'environ 12 postes et 16 lignes, inspiré d'une topologie insulaire (une boucle principale + des antennes).
3. Écrire `scripts/init_db.py` et `scripts/generer_demo.py` (historique sur 3 mois + programme de travaux sur 2 mois à venir).
4. Implémenter le service `etat_a(t)` avec ses tests, puis la route `GET /api/etat`.
