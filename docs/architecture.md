# Architecture

## Vue d'ensemble

```mermaid
flowchart LR
    subgraph Navigateur
        UI["Front Svelte 5 + D3<br/>schéma SVG, frise, comparaison, simulation"]
    end
    subgraph Serveur["Serveur (local ou conteneur Docker)"]
        API["API REST FastAPI<br/>backend/app/api"]
        SVC["Services métier<br/>état à t, contraintes, N-1, secours,<br/>comparaison, chronologie, exports"]
        IMP["Imports<br/>CSV configurables, classeur EDF"]
        DB[("SQLite<br/>états des lignes, transits,<br/>consommations, journal")]
        CFG[["config/*.yaml"]]
    end
    FICH[("Fichiers sources :<br/>historique, programme de travaux,<br/>transits, consommations")]

    UI -- "JSON (REST)" --> API
    API --> SVC
    SVC --> DB
    FICH --> IMP --> DB
    CFG -. paramètre .-> API
    CFG -. paramètre .-> SVC
    CFG -. paramètre .-> IMP
```

- **Une seule source de vérité par sujet.** La topologie et toutes les règles viennent des
  fichiers YAML. La base ne contient que des données datées : états des lignes, transits,
  consommations. Elle garde aussi une copie de la topologie pour garantir, par clés étrangères,
  que les données importées concernent des ouvrages connus.
- **Logique métier pure et testable.** Les calculs (`etat_a`, analyse N-1, contraintes,
  secours, comparaison) prennent des objets en entrée et n'accèdent pas à la base. Seules de
  fines fonctions d'orchestration lisent la base (`etat_reseau_a`, `simuler`…).
- **Calcul côté serveur.** Le front affiche des résultats sans rien recalculer : tracés des
  lignes, disposition des sous-schémas, contraintes et risques arrivent tout faits. Le front et
  les exports dessinent donc exactement la même chose.
- **Carte EDF.** À l’import, le contour GeoJSON et les coordonnées GPS du classeur sont
  projetés dans le même repère. `/api/reseau` transmet le contour et les tracés à l’interface
  SVG. Un poste sans coordonnées reste dans le graphe, avec ses liaisons.

## Organisation du code

| Dossier | Contenu |
|---|---|
| `backend/app/api/` | une route par thème (`routes_etat`, `routes_simulation`…), dépendances, sécurité, erreurs |
| `backend/app/services/` | `etat` (état à t), `analyse_n1` et `topologie` (graphe), `contraintes`, `secours`, `simulation`, `diff`, `chronologie`, `schema_poste`, `geometrie`, `exports/`, `realimentation`, `planification`, `estimation_cout` (+ `geographie`, `relief`), `opendata`, `carte3d` (vue 3D) |
| `backend/app/imports/` | `lecteurs` (CSV), `xlsx` (classeur Excel), `conversion` (contrôles), `service` (import complet), `reference_edf` |
| `backend/app/db/` | `schema.sql`, `connexion` (création, synchronisation de la topologie), `depot` (requêtes paramétrées) |
| `backend/app/models/` | `config` (fichiers YAML), `domaine` (objets métier), `api` (requêtes et réponses) |
| `frontend/src/` | `App.svelte`, `components/` (Schema, FriseTemporelle, panneaux…), `lib/` (état global, client API, géométrie, export) |
| `scripts/` | création de la base, imports, jeu de démonstration |

## Calcul d'une situation : `GET /api/etat?t=…`

```mermaid
sequenceDiagram
    participant F as Front
    participant R as routes_etat
    participant E as services.etat
    participant D as db.depot
    participant A as analyse_n1, contraintes, secours
    F->>R: GET /api/etat?t=2026-12-15T10:00
    R->>E: etat_reseau_a(t, maintenant)
    E->>D: périodes qui contiennent t
    E->>E: etat_a : historique si t ≤ maintenant, sinon prévisionnel ;<br/>la période la plus récente l'emporte ; à défaut, état par défaut
    E->>D: textes de contraintes, consommations de la semaine
    E->>A: analyse N-1 (graphe), règles YAML, textes, secours
    A-->>E: contraintes, lignes critiques, bilans de secours
    E-->>R: EtatReseau
    R-->>F: JSON
```

La **simulation** (`POST /api/simulation`) suit le même chemin. Elle construit une copie du
réseau complétée des postes et lignes ajoutés, remplace l'état des lignes citées, vérifie la
règle « ne pas isoler une source » (parcours en largeur, `topologie.sources_isolees`), puis
relance l'analyse ; rien n'est enregistré. Côté front, le scénario est une valeur immuable
(`lib/scenario.ts`) gérée par un historique annuler / rétablir (`lib/historique.ts`) ; la carte
pré-contrôle la règle avec le même parcours (`lib/graphe.ts`) pour répondre immédiatement, et
revient au dernier scénario accepté si le serveur refuse. La **comparaison** (`GET /api/diff`)
calcule deux situations puis leurs différences.

Dans le profil issu du classeur EDF, la couverture de chaque feuille horaire remplace cette
bascule temporelle. À un instant non couvert, la réponse d’état indique une temporalité
inconnue et ne contient aucun état de ligne.

## Analyse N-1 (cœur du défi)

Le réseau est vu comme un graphe dont les postes sont les sommets et les lignes en service les
arêtes ; deux lignes parallèles restent deux arêtes. L'analyse ajoute une **source virtuelle**,
reliée à chaque source réelle (centrale, interconnexion) par deux arêtes, puis cherche les
**ponts** du graphe, c'est-à-dire les lignes dont la perte le coupe en deux (algorithme de Tarjan) :

- **poste hors tension** : plus relié à la source virtuelle ;
- **ligne critique** : un pont dont la perte couperait des postes encore alimentés (liste fournie) ;
- **poste en antenne** : sécurisé quand toutes les lignes sont en service, mais plus maintenant.

Le **bilan de secours** de chaque poste coupé, ou menacé de l'être, compare sa consommation de
la semaine à sa capacité de reprise de la saison (`reprise_mw` dans `reseau.yaml`).

## Modèle de données

```mermaid
erDiagram
    postes ||--o{ lignes : "poste_a / poste_b"
    postes ||--o{ transformateurs : "contient"
    postes ||--o{ consommations_postes : "par semaine"
    lignes ||--o{ etats_lignes : "historique + prévisionnel"
    lignes ||--o{ transits : "mesures"
    lignes ||--o{ contraintes_lignes : "textes"
    etats_lignes {
        text ligne_id
        text debut
        text fin "NULL = en cours"
        text etat
        text annotation
        text reference
        text source "historique | previsionnel"
    }
```

Les dates sont du texte ISO 8601 en heure locale (`AAAA-MM-JJTHH:MM:SS`) : l'ordre
alphabétique est l'ordre chronologique. Le schéma complet est dans
[`backend/app/db/schema.sql`](../backend/app/db/schema.sql).

## Déploiement

- **Local** : `uvicorn backend.app.main:app` pour l'API, `npm run dev` pour le front (les appels
  `/api` passent par le proxy de Vite).
- **Docker** : `docker compose up -d --build`. L’image compile le front et l’API le sert à la
  racine. Le conteneur monte le dossier local `prive/`, importe le classeur EDF au premier
  lancement et conserve la base générée pour les démarrages suivants. Le port 8011 est
  accessible en local.

## Sécurité

- Requêtes SQL toujours paramétrées ; YAML lu en mode sûr (`safe_load`) ; clés inconnues refusées.
- En-têtes HTTP : `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, politique de contenu.
- CORS limité aux origines configurées ; jeton optionnel pour les imports via l'API
  (`HTB_JETON_IMPORT`) ; extension et taille des fichiers contrôlées ; intervalles de dates bornés.
- Conteneur exécuté sans privilèges. Les données EDF restent hors de l’image Docker et sont
  montées depuis `prive/` au démarrage.
