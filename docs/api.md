# API REST

Toutes les routes sont préfixées par `/api`. La documentation interactive, générée
automatiquement avec tous les schémas, est sur **`/api/docs`**.
Toutes les routes de l'API et la documentation exigent une session, à l'exception de la connexion,
de la vérification de session et du contrôle de santé. La session est un cookie HTTP-only.

Les dates s'écrivent en ISO 8601, en **heure locale sans fuseau** (`2026-12-10T14:00`). Une date
qui précise un fuseau (`…Z`, `…+01:00`) est convertie dans le fuseau configuré. Quand `t` est
omis, la situation calculée est celle de **maintenant**.

| Méthode et route | Rôle |
|---|---|
| `POST /api/auth/login` | ouvrir une session avec `{ "username": "...", "mot_de_passe": "..." }` |
| `GET /api/auth/session` | indiquer si une session est active |
| `POST /api/auth/logout` | fermer la session |
| `GET /api/sante` | contrôle de vie : statut, version, maintenant |
| `GET /api/config` | paramètres d'affichage : états, couches, types de postes, gravités, plages de données |
| `GET /api/reseau` | topologie, tracés schématiques et fond de carte éventuel |
| `GET /api/etat?t=` | situation à `t` : état des lignes, contraintes, risques N-1, secours |
| `GET /api/diff?t1=&t2=` | différences entre deux instants |
| `POST /api/planification` | meilleur créneau pour des travaux : créneaux classés par risque ajouté, détail jour par jour |
| `POST /api/realimentation` | chemins pour réalimenter un poste hors tension (lignes à fermer, manœuvres, contraintes, surcharges) |
| `POST /api/simulation` | situation à `t` après des coupures, remises en service et ajouts virtuels d'ouvrages |
| `GET /api/transits?t=` | dernière mesure de transit de chaque ligne (validité configurable) |
| `GET /api/evenements?debut=&fin=` | travaux et états spéciaux sur un intervalle (≤ 400 jours) |
| `GET /api/visualisation?debut=&fin=` | profils de consommation hebdomadaires et événements classés sur un intervalle (≤ 1 830 jours) |
| `GET /api/hors-connexion` | préparer une copie de consultation avec les situations, événements et transits des dernières années de données, jusqu’à cinq années civiles |
| `GET /api/secours?annee=` | liaisons de secours (« sous-lignes ») : reprise hiver / été et activabilité semaine par semaine |
| `GET /api/secours/{poste}?t=` | le secours de ce poste est-il nécessaire et activable à cet instant ? |
| `GET /api/scenarios` · `POST /api/scenarios` | simulations sauvegardées : liste, sauvegarde (validée par une simulation) |
| `GET /api/scenarios/{id}/comparaison?t=` | situation réelle à `t` ↔ simulation sauvegardée : état simulé et différences |
| `GET /api/scenarios/{id}/etat` · `DELETE /api/scenarios/{id}` | situation simulée d'une sauvegarde ; suppression |
| `GET /api/systeme?t=` | système électrique de l'île (open data EDF Corse) : production par filière, eCorsicaWatt, bilan annuel |
| `GET /api/opendata/production-installee` | puissance installée par commune et par filière (registre des installations) |
| `GET /api/opendata/reseau-hta` | lignes HTA aériennes et souterraines projetées sur le schéma, et leur style |
| `GET /api/carte3d?t=&scenario=` | vue 3D : relief, postes (puissance), lignes (état, transit signé) ; réel ou simulation sauvegardée |
| `GET /api/opendata/orthophoto` | photographie aérienne IGN (JPEG) drapée sur le relief de la vue 3D |
| `GET /api/contraintes/fenetres?debut=&fin=` | contraintes d'un intervalle avec leurs horaires (≤ 31 jours) |
| `GET /api/postes/{id}/schema?t=` | sous-schéma unifilaire d'un poste, disposition prête à dessiner |
| `GET /api/export/{svg,png,pdf}?t=&transits=` | schéma du réseau (rendu serveur) |
| `GET /api/export/docx?jour=&heure=` | rapport Word d'une journée |
| `GET /api/export/comparaison?t1=&t2=` | résumé Word de la comparaison de deux instants (écarts, deux schémas, contraintes et risques N-1 apparus ou disparus) |
| `POST /api/import/{historique,travaux,transits,consommations}` | import d'un fichier (multipart, champ `fichier`) |
| `GET /api/imports` | journal des derniers imports |

Avec le classeur EDF, `/api/config` expose les plages horaires sous `couverture_reference`.
`/api/reseau` renvoie un `fond_carte` dans le même repère que les postes. Les coordonnées
absentes sont représentées par `null` et les liaisons qui en dépendent ont un tracé vide.

Pour une date hors couverture, `/api/etat` renvoie une `temporalite` nulle et aucune information
d’état. `/api/diff` indique `donnees_disponibles: false` si l’une des deux dates est hors
couverture. Le champ `analyse_n1_disponible` indique si la situation permet un calcul N-1.

Pour le tableau de bord, `/api/visualisation` renvoie les valeurs disponibles en MW
par poste et par semaine, et les événements qui chevauchent `[debut, fin[`.
La catégorie `indisponibilite` conserve les périodes historiques du classeur dont le
motif est absent. Les catégories `consignation` et `etat_special` désignent les périodes
de travaux identifiées et les autres états hors fonctionnement normal. Le courant et
la tension illustratifs sont générés par l’interface. Les intervalles
`plages_hors_service` indiquent où le courant simulé vaut zéro et où la tension
est laissée absente.

Le navigateur chiffre la réponse de `/api/hors-connexion` avant de l’enregistrer. Les réponses
de l’API sont envoyées avec `Cache-Control: no-store`.

## Exemples

### `GET /api/etat?t=2026-12-10T10:00`

```json
{
  "instant": "2026-12-10T10:00:00",
  "maintenant": "2026-12-10T10:25:10",
  "temporalite": "historique",
  "simulation": false,
  "lignes": [
    {
      "ligne_id": "L03", "etat": "consignee", "en_service": false, "source": "historique",
      "annotation": "Remplacement de chaînes d'isolateurs", "reference": null,
      "debut": "2026-12-09T08:00:00", "fin": null
    },
    { "ligne_id": "L01", "etat": "sous_tension", "en_service": true, "source": "defaut",
      "annotation": null, "reference": null, "debut": null, "fin": null }
  ],
  "contraintes": [
    {
      "id": "TOPO-ANT-P04", "type": "antenne", "gravite": "attention", "origine": "topologie",
      "message": "SIROCCO (P04) est alimenté en antenne : la perte de L02 le mettrait hors tension (N-1 non garanti).",
      "regle_id": null, "lignes_declenchantes": [], "lignes": ["L02"], "postes": ["P04"],
      "valeur_mw": null
    }
  ],
  "risques_n1": [
    {
      "ligne_id": "L02", "postes_coupes": ["P04"], "deficit_total_mw": 10.1,
      "bilans": [{ "poste_id": "P04", "consommation_mw": 24.1, "reprise_mw": 14.0,
                   "deficit_mw": 10.1, "statut": "partiel" }]
    }
  ],
  "secours": []
}
```

Origines possibles d'une contrainte : `regle` (règle de `contraintes.yaml`), `topologie`
(analyse N-1), `texte` (texte importé, affiché tant que sa ligne est hors service), `secours`
(reprise insuffisante d'un poste hors tension).

### `POST /api/simulation`

```json
{
  "instant": "2026-12-10T10:00",
  "lignes_hors_service": ["L12"],
  "lignes_en_service": [],
  "postes_ajoutes": [{ "id": "SIM-P1", "emplacement_id": "E06", "type": "poste_source", "tension_kv": 90 }],
  "lignes_ajoutees": [
    { "id": "SIM-L1", "poste_a": "P04", "poste_b": "SIM-P1", "tension_kv": 90 },
    { "id": "SIM-L2", "poste_a": "SIM-P1", "poste_b": "P11", "tension_kv": 90 }
  ]
}
```

`lignes_sinistrees` liste les lignes mises hors service par une catastrophe naturelle simulée :
comme les coupures, mais elles peuvent isoler une source (une catastrophe ne se décide pas) et
`/api/realimentation` ne les propose jamais à la fermeture.

Réponse au même format que `/api/etat`, avec `"simulation": true` et `"source": "simulation"`
pour les lignes concernées (y compris les lignes ajoutées). Les postes ajoutés prennent la
position et le nom de leur emplacement (`GET /api/reseau` › `emplacements`) ; `type` et
`tension_kv` sont facultatifs (par défaut : premier type non source, plus petite tension).
Un poste ajouté accepte aussi `nom` (sinon celui de l'emplacement), `consommation_mw`
(consommation de référence, la même chaque semaine) et `reprise_mw`
(`{"hiver": 5, "ete": 6}`, capacité de reprise du secours) : comme pour un poste réel, ils
alimentent le bilan de secours d'un poste hors tension et celui des risques N-1. Dans
l'interface, ces informations se saisissent dans le formulaire qui s'ouvre à la pose.

Une ligne ajoutée accepte `type_liaison` (`aerienne`, `souterraine`… : clés de
`config/couts.yaml`, défaut : la première). La réponse contient alors `estimations` : pour
chaque ligne ajoutée, son **coût indicatif** et le détail du calcul :

```json
{ "ligne_id": "SIM-L1", "type_liaison": "aerienne", "libelle_type": "Aérienne",
  "tension_kv": 90, "distance_directe_km": 49.2, "longueur_km": 59.0, "km_mer": 0.0,
  "zones": [{ "categorie": "natura_2000", "libelle": "Site Natura 2000", "km": 14.3,
              "multiplicateur": 1.3, "noms": ["…"] }],
  "relief": { "denivele_cumule_m": 7120, "m_par_km": 144.7, "altitude_max_m": 2211,
              "classe": "Montagne", "multiplicateur": 1.35 },
  "cout": 26.4, "devise": "M€", "geographie_connue": true, "alertes": ["…"] }
```

`geographie_connue` vaut `false` quand une extrémité n'a pas de coordonnées GPS (réseau de
démonstration) : la longueur est alors déduite du schéma, sans mer, zones ni relief. Un type de
liaison inconnu renvoie `422`.
Pour simuler la perte d'un **second ouvrage**, citez les deux lignes.

Erreurs `422` : ligne ou poste inconnu, ligne citée dans les deux listes, emplacement inconnu
ou déjà occupé, identifiant en double, et **source isolée** : une action qui laisserait une
source reliée à aucun autre poste est refusée (règle `contraintes.yaml › simulation`). Une
source déjà isolée dans la situation réelle ne bloque pas la simulation.

### `GET /api/secours` et `GET /api/secours/{poste}?t=`

Les **liaisons de secours** (« sous-lignes ») sont les moyens de tension inférieure (réseau
HTA) qui peuvent reprendre la charge d'un poste dont l'alimentation HTB est perdue. Elles
viennent de la feuille `contrainte_postes_antenne` du classeur EDF : capacité de reprise
« N-2 limite » par saison et consommation de référence de chaque semaine. Le classeur ne dit
pas toujours depuis quels postes voisins le secours est réalimenté. Une liaison est rattachée
à un poste (`SEC-<poste>`) et son **origine** (`postes_secours`) est :

- `renseignee` : donnée confirmée par EDF (`secours_depuis` dans reseau.yaml, rempli à l'import
  depuis le fichier local `prive/sources/liaisons_secours.txt`) ;
- `deduite` : toutes les lignes HTB du poste vont au même voisin (liaison unique), le secours
  est supposé venir de ce voisin ;
- `a_confirmer` : plusieurs voisins possibles, listés dans `candidats` du plus proche au plus
  éloigné ; `postes_secours` est vide.

**Condition d'activation** : une semaine donnée, la liaison est `activable` si la capacité de
reprise de la saison couvre toute la consommation (`statut` `couvert`). Sinon : `partiel`
(déficit en MW), `aucun` (reprise nulle) ou `inconnu` (donnée manquante). La saison d'une
semaine dépend de son jeudi et des `mois_hiver` de `contraintes.yaml › secours`.

```json
{ "id": "SEC-P03", "poste_id": "P03", "nom_poste": "LEVANTE",
  "reprise_mw": { "hiver": 25, "ete": 30 }, "semaines_activables": 41,
  "semaines": [{ "semaine": 2, "saison": "hiver", "consommation_mw": 28.0,
                 "reprise_mw": 25, "deficit_mw": 3.0, "statut": "partiel", "activable": false }] }
```

`GET /api/secours/P03?t=2026-01-07T10:00` renvoie la semaine de l'instant (même format),
`alimente` (le poste est-il encore relié à une source ? `null` si l'état est inconnu),
`secours_necessaire`, `postes_secours` et `postes_secours_alimentes` (le secours n'a de sens
que si ses postes d'origine sont eux-mêmes alimentés ; `null` si l'origine est à confirmer). Pour un calculateur « si la ligne saute » : les postes coupés par la
perte d'une ligne sont dans `risques_n1` de `/api/etat` ou de `/api/simulation` (avec la ligne
mise hors service) ; leur secours se lit ensuite ici.

### `POST /api/planification`

Corps : `{ "lignes": ["L02"], "duree_jours": 3, "debut": "2026-12-14", "fin": "2026-12-31" }`.
Chaque journée de la fenêtre est évaluée (à `planification.heure_echantillon`) avec et sans la
consignation des lignes ; la différence de pénalité de santé (`sante_reseau`) est le *surcoût de
risque* du jour. Réponse : `jours` (surcoût, score, risques N-1 par journée), `creneaux` (au plus
`planification.creneaux_max`, le moins risqué d'abord : le premier est recommandé) et
`pire_surcout`. Les créneaux contenant un jour sans donnée, ou où la consignation isolerait une
source, sont écartés. Les bornes (durée, largeur de fenêtre, nombre de lignes) sont dans
`application.yaml › planification` ; au-delà : `422`. Rien n'est enregistré.

### `POST /api/realimentation`

```json
{ "poste_id": "P04", "instant": "2026-12-10T10:00", "lignes_hors_service": ["L02", "L03"] }
```

Cherche comment remettre `poste_id` sous tension. Le scénario (`lignes_hors_service`,
`lignes_en_service`, mêmes champs que `/api/simulation`) est facultatif : sans lui, la situation
réelle à l'instant sert de départ. Réponse :

* `statut` : `deja_alimente`, `chemin_trouve` ou `aucun_chemin` ;
* `propositions` : jusqu'à `realimentation.propositions_max` chemins classés (la première est
  recommandée : moins de manœuvres, puis moins de kilomètres). Chacune donne les `etapes`
  (ligne, sens, `a_fermer`, charge estimée, capacité, `surcharge` : `ok`, `surcharge` ou
  `inconnue`), les `lignes_a_fermer`, le nombre de `manoeuvres`, les `postes_realimentes`, la
  `charge_reprise_mw` et les `contraintes` à respecter (`nouvelle` : apparue avec les manœuvres).

Erreur `422` : poste ou ligne inconnus, scénario incohérent, date non couverte, ou aucune source
d'énergie renseignée (l'analyse du réseau en dépend).

### Open data EDF Corse (`/api/systeme`, `/api/opendata/…`)

`GET /api/systeme?t=` renvoie `production` (total, filières avec MW et part, part
renouvelable, coût moyen si publié), `ecorsicawatt` (signal de tension du système, si l'heure
est couverte) et `annuel` (production, part renouvelable et CO2 de l'année, ou de la dernière
publiée). `production.source` dit d'où vient la mesure : `temps_reel` (jeu en direct, quelques
semaines), `mesure_horaire` (2019 → dernière année publiée) ou `reference` (instant non
couvert : même jour et même heure de la dernière année disponible). Les couches
`production-installee` et `reseau-hta` sont vides pour un réseau sans communes ni projection
GPS (réseau de démonstration).

### Vue 3D (`GET /api/carte3d`)

Tout ce que la vue 3D affiche, en une réponse :

- `relief` : grille d'altitudes IGN (RGE ALTI®) placée dans le repère du schéma (`x_min`,
  `y_min`, `pas_x`, `pas_y`, `nx` × `ny`, `unites_par_metre`) et `orthophoto` (adresse et emprise
  de la photographie aérienne). `null` pour un réseau sans projection GPS (démonstration) ;
- `postes` : position, `source`, `alimente`, `puissance_mw` (source : puissance injectée sur
  ses lignes ; poste : consommation de référence de la semaine) et `simule` ;
- `lignes` : `en_service`, `couleur` de l'état, `transit_mw` signé (positif de `poste_a` vers
  `poste_b` : sens du courant) et `simule` ;
- `transits_de_reference` : sans mesure à l'instant (prévisionnel), date de la mesure reprise
  (même jour, même heure de la dernière année mesurée) ;
- `scenario` : avec `?scenario=<id>`, nom de la simulation sauvegardée affichée, à son propre
  instant, sur le réseau complété de ses ouvrages ajoutés (`404` si elle n'existe pas).

### Simulations sauvegardées (`/api/scenarios`)

```json
POST /api/scenarios
{ "nom": "Coupure LEVANTE - SIROCCO", "instant": "2026-12-10T10:00",
  "scenario": { "lignes_hors_service": ["L02"], "lignes_en_service": [],
                "postes_ajoutes": [], "lignes_ajoutees": [] } }
```

Le scénario (mêmes champs que `/api/simulation`) est d'abord **simulé à son instant** : s'il
est refusé (ligne inconnue, source isolée…), rien n'est enregistré (`422`). Réponse `201` :
le scénario avec son `id` et sa date de création. Au-delà de `api.scenarios_max`
(`application.yaml`), la sauvegarde est refusée. Les scénarios sont en base, donc partagés par
tous les utilisateurs.

`GET /api/scenarios/{id}/comparaison?t=` renvoie `scenario`, `etat` (situation simulée,
recalculée à l'instant du scénario avec les données actuelles) et `diff` : situation réelle à
`t` → simulation, au format de `/api/diff`, avec en plus `lignes_ajoutees` (ouvrages simulés).
C'est ce qu'affiche l'onglet Comparaison quand on choisit une simulation sauvegardée.

### `GET /api/diff?t1=2026-12-10T10:00&t2=2026-12-15T22:00`

```json
{
  "t1": "2026-12-10T10:00:00", "t2": "2026-12-15T22:00:00",
  "changements": [
    { "ligne_id": "L12", "etat_modifie": true, "annotation_modifiee": true,
      "avant": { "etat": "sous_tension", "…": "…" }, "apres": { "etat": "consignee", "…": "…" } }
  ],
  "contraintes_apparues": [{ "id": "R04-1", "gravite": "critique", "…": "…" }],
  "contraintes_disparues": [{ "id": "R02-1", "…": "…" }],
  "nb_contraintes_maintenues": 0
}
```

### `POST /api/import/travaux` : fichier refusé (422)

```json
{
  "detail": "2 erreur(s) : rien n'a été importé.",
  "erreurs": [
    "ligne 2 : ligne inconnue 'L99'",
    "ligne 3 : date invalide '2026-12-12' (format attendu : %d/%m/%Y %H:%M)"
  ]
}
```

## Codes de retour

| Code | Cas |
|---|---|
| 200 | succès |
| 401 | session absente/invalide, identifiants invalides ou import sans le jeton attendu |
| 404 | poste inconnu |
| 413 / 415 | fichier trop volumineux / extension refusée |
| 422 | paramètre invalide, fichier refusé, scénario de simulation incohérent, intervalle trop long |
| 501 | export indisponible (matplotlib ou python-docx absent) |
