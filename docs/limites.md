# Limites du prototype

Prototype réalisé en deux jours : voici ce qu'il ne fait pas, ou fait de façon simplifiée.

## Analyse du réseau

- **Analyse N-1 purement topologique.** Elle détermine qui reste relié à une source : pas de
  calcul de répartition des flux (*load flow*), ni de surcharge des lignes et des
  transformateurs, ni de tenue de tension. Une ligne « critique » coupe des postes, mais une
  surcharge consécutive à une perte n'est pas détectée.
- **Réalimentation automatique** : plus court chemin pondéré (manœuvres, puis kilomètres) sur
  la topologie. Toute ligne hors service est jugée refermable, sans vérifier qu'une consignation
  pour travaux puisse être levée ; l'ordre des manœuvres n'est pas établi. La charge d'une ligne
  est estimée (transit mesuré + puissance reprise, sans répartition des flux) et comparée à une
  capacité qu'il faut renseigner (`capacite_mw`) ; sans elle, la surcharge est « inconnue ».
- **Contraintes métier statiques.** Les règles « si ces lignes sont ouvertes, alors… » sont
  écrites à la main dans `contraintes.yaml`, et celles du dépôt sont fictives.
- **Simulation au niveau des lignes uniquement.** On ne consigne ni disjoncteur ni jeu de
  barres : le sous-schéma d'un poste est généré (barres, départs, transformateurs) et non issu
  de données réelles.
- **Secours** : comparaison simple de la consommation de la semaine à une capacité de reprise
  saisonnière, sans tenir compte de l'heure (pointe), du découpage de la charge ni des manœuvres
  HTA.
- **Sources d’alimentation** : le classeur omet cette liste. L’analyse N-1 exige de la
  renseigner à l’import.

## Temps

- Dates en heure locale sans fuseau : le changement d'heure n'est pas géré. L'heure en double
  de l'automne est ambiguë.
- **L'historique fait foi jusqu'à « maintenant », le prévisionnel ensuite.** Une indisponibilité
  en cours dans l'historique n'est donc pas prolongée dans le futur si le programme de travaux
  ne la mentionne pas. Pour le classeur EDF, les plages des feuilles horaires désignent la
  source à chaque instant. Les dates sans couverture affichent des états inconnus.
- Résolution : la seconde pour les états, l'heure pour la frise et les transits.

## Données et imports

- Seuls les fichiers CSV sont configurables sans code. Le lecteur xlsx est minimal : valeurs
  brutes, sans formules ni dates saisies comme du texte.
- Un nouveau programme de travaux remplace entièrement le précédent : pas d'historique des
  versions du programme.
- SQLite convient à un usage local ou en petite équipe (un seul processus écrit à la fois).

## Interface

- Le front passe la vérification de types (`npm run check`), le linter et la compilation, mais
  il n'a **pas de tests automatisés** (composants ou parcours dans un navigateur). Son
  comportement dans un navigateur (zoom, frise, simulation, fenêtres de détail) est à
  vérifier à la main avant la démonstration.
- Le classeur fournit les coordonnées des postes et les extrémités des liaisons. La carte
  trace les connexions sous forme schématique. Une liaison a une extrémité sans coordonnées.
- Format écran d'ordinateur uniquement : pas de version mobile, pas de mode sombre, pas
  d'usage hors connexion.
- Le rapport Word est limité à 8 sous-schémas de postes ; pas de version PowerPoint ni HTML.

## Sécurité

- Pas de comptes utilisateurs : l'API est en lecture libre et seul l'import peut exiger un
  jeton. En production, il faudrait placer l'application derrière un mandataire inverse
  (*reverse proxy*) avec HTTPS et authentification.
- La politique de contenu autorise les styles en ligne (`'unsafe-inline'`), nécessaires au
  rendu des composants.

## Bonus non réalisés

- Couche open data (portail opendata-corse.edf.fr : production par filière, eCorsicaWatt).
- Serveur MCP pour piloter l'application depuis un assistant IA (sur données anonymisées
  uniquement).
