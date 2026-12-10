# Formats des fichiers importés

Chaque format est décrit dans `config/imports.yaml` : séparateur, encodage, format de date,
correspondance des colonnes et vocabulaire des états. Si le format réel d'une source change, on
modifie ce fichier et non le code, tant qu'il s'agit d'un CSV.

**Contrôle des fichiers.** Toutes les lignes sont vérifiées : ligne ou poste inconnu, date mal
formée, état inconnu, fin antérieure au début… Si une seule erreur est trouvée, **rien** n'est
importé et la liste complète des erreurs est renvoyée, ligne par ligne. Des périodes qui se
chevauchent sur une même ligne produisent un simple avertissement : à un instant donné, la plus
récente l'emporte.

## Formats CSV du jeu de démonstration

| Type d'import | Format | Colonnes | Politique |
|---|---|---|---|
| historique | `historique_csv` | `ligne;debut;fin;etat;commentaire` (dates `AAAA-MM-JJ HH:MM`) | ajoute ou met à jour (clé : ligne + début) |
| travaux | `travaux_csv` | `reference;ouvrage;date_debut;date_fin;regime;libelle` (dates `JJ/MM/AAAA HH:MM`) | **remplace** le programme précédent |
| transits | `transits_csv` | `ligne;horodatage;transit_mw` | ajoute ou remplace (clé : ligne + horodatage) |
| consommations | `consommations_csv` | `poste;semaine;consommation_mw` | ajoute ou remplace (clé : poste + semaine) |

Une `fin` vide signifie « en cours, fin inconnue ». Les valeurs d'état sont traduites par
`valeurs_etat`, sans tenir compte des majuscules : par exemple `CONSIGNATION` → `consignee`.

Exemple de programme de travaux :

```
reference;ouvrage;date_debut;date_fin;regime;libelle
TRV-0024;L03;09/12/2026 08:00;12/12/2026 17:00;CONSIGNATION;Remplacement de chaînes d'isolateurs
TRV-0025;L04;14/12/2026 16:00;14/12/2026 22:00;REGIME_SPECIAL;Limitation thermique : forte chaleur
```

## Classeur de référence EDF (`reseau_et_contraintes_reference.xlsx`)

Il s'importe avec `scripts/importer_reference_edf.py`. Les noms des feuilles et des colonnes
sont dans la section `reference_edf` de `imports.yaml`.

| Feuille | Format | Conversion |
|---|---|---|
| `postes` | `name`, `Latitude`, `Longitude` | postes projetés dans le même repère que le contour IGN |
| `lignes` | `name` = `PosteA-PosteB`, suffixe `_A`/`_B` pour un second circuit | lignes |
| `lignes_dispo_histo` | horaire, format large (1 colonne par ligne), 1 = disponible | périodes historiques indisponibles et plages couvertes |
| `evenements_prev` | `name`, `outage_begin`, `outage_end`, `duration_h` | références et fins annoncées des événements |
| `lignes_dispo_prev` | horaire, format large | périodes prévisionnelles indisponibles et plages couvertes |
| `lignes_puissance_histo` | horaire, format large, MW | transits |
| `contraintes_texte` | `line`, `constraint number`, `texte` | textes affichés quand la ligne est hors service |
| `contrainte_postes_antenne` | matrice : reprises hiver / été (lignes 2-3), postes (ligne 4), semaines (dès la ligne 5) | consommations hebdomadaires et `reprise_mw` des postes |

Conventions constatées dans le classeur :

- Un événement « 08:00 → 17:00 » rend indisponibles les créneaux horaires de 08:00 à 17:00
  **inclus** dans la table horaire. `duration_h` compte ces créneaux, d'où 106 h pour un
  chantier du lundi 08:00 au vendredi 17:00. La carte suit les créneaux du classeur
  et l’annotation conserve l’heure de fin annoncée de l’événement quand ils concordent.
- Le contrôle de cohérence compare les deux représentations dans les deux sens. Sur le
  classeur fourni, il ne relève **aucune** incohérence.
- Une liaison du classeur cite un poste **resté en clair** (nom réel), absent de la feuille
  `postes`. D’après l’équipe EDF, il s’agit d’un poste déjà anonymisé : le fichier local
  `prive/sources/renommages.txt` (une ligne `ANCIEN=NOUVEAU`, ignoré par git pour ne jamais
  versionner le nom réel) le ramène à son identifiant à chaque import, Docker compris.
  Le renommage s’applique partout : postes, noms de lignes, tables horaires, événements et
  texte des contraintes. L’option `--renommer ANCIEN=NOUVEAU` fait de même pour un import.
  Sans ce fichier, le poste reste sans position et sa liaison n’a pas de tracé.
- La feuille `contrainte_postes_antenne` donne la capacité de reprise du **secours HTA** de
  chaque poste, mais pas toujours les postes d’où il vient. Le fichier local
  `prive/sources/liaisons_secours.txt` (une ligne `Poste10=Poste24` ou `Poste10=Poste24,Poste43`,
  ignoré par git) renseigne les réponses d’EDF ; à défaut, l’origine est déduite pour un poste
  qui n’a qu’un voisin HTB et reste « à confirmer » sinon (`GET /api/secours`).
- La tension de référence est réglable via `tension_kv` (90 kV par défaut).
  Les sources de l’analyse N-1 sont, par défaut (`--sources auto`), les postes absents de
  la matrice des consommations, règle confirmée par EDF ; `--sources` permet de les lister.

Le classeur contient des coordonnées GPS et un nom de poste en clair. Les fichiers issus de
l’import sont enregistrés dans `prive/reference_edf/`.

## Ajouter un nouveau type de fichier

1. **Fichier tabulaire CSV** : ajoutez un format dans `imports.yaml`, sans écrire de code.
2. **Autre type** (Excel, JSON…) : écrivez une fonction `lire_xxx(contenu: bytes,
   format_fichier) -> list[LigneBrute]`, enregistrez-la dans `LECTEURS`
   (`backend/app/imports/lecteurs.py`), puis déclarez `type: xxx` dans le format. Les contrôles
   et l'enregistrement en base restent identiques.
