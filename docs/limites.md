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
- **Catastrophes naturelles** : zones circulaires posées à la main (pas de cartographie des
  aléas, ni d'intensité ou de durée) ; les ouvrages touchés sont mis hors service selon des
  règles simples et paramétrables. Le risque littoral exige le fond de carte (rivage) ; les
  ouvrages ajoutés par la simulation ne sont pas touchés.
- **Contraintes métier statiques.** Les règles « si ces lignes sont ouvertes, alors… » sont
  écrites à la main dans `contraintes.yaml`, et celles du dépôt sont fictives.
- **Simulation au niveau des lignes uniquement.** On ne consigne ni disjoncteur ni jeu de
  barres : le sous-schéma d'un poste est généré (barres, départs, transformateurs) et non issu
  de données réelles.
- **Carte légèrement schématisée.** Pour la lisibilité, les postes du classeur EDF distants de
  moins de 40 unités (environ 5 km) sont écartés à l'import (`ecart_min_postes` dans
  `imports.yaml`) : leur position affichée peut s'écarter de quelques kilomètres de la réalité.
- **Liaisons de secours sans topologie.** Le classeur donne, par poste, la capacité de reprise
  par saison et la consommation par semaine, mais pas les postes voisins qui réalimentent le
  secours : les « sous-lignes » ne sont donc pas tracées sur la carte (`GET /api/secours`).
- **Vue 3D.** Le relief est une grille d'environ 700 m (les sommets sont un peu écrêtés) et
  il est exagéré ×3,2 pour être lisible ; la photographie aérienne est à ≈ 45 m par pixel. Les
  lignes sont des arcs stylisés, pas leurs tracés réels (EDF ne les publie plus). Sans transit
  mesuré à l'instant (prévisionnel), le sens du courant reprend la même heure de la dernière
  année mesurée, et la vue le signale. Elle demande un navigateur avec WebGL ; three.js
  (≈ 140 Ko compressés) n'est chargé qu'à l'ouverture de la vue.
- **Open data EDF Corse.** La production horaire publiée s'arrête à la dernière année complète
  (2024) : pour un instant de 2025 ou 2027 (classeur EDF), le panneau montre le **profil de
  référence** (même jour, même heure de 2024) et le dit. Le coût de production n'est publié que
  pour 2019. Le temps réel et eCorsicaWatt sont lus en direct (connexion nécessaire) et ne
  couvrent que les dernières semaines et les jours à venir. La consommation proposée pour un
  poste posé est la **moyenne annuelle** de la commune, pas sa pointe. Les tracés HTA sont
  simplifiés (≈ 80 m) et ne sont pas reliés aux postes : ils montrent où passe le réseau de
  secours, sans en déduire la topologie.
- **Coût des nouvelles lignes : estimation indicative.** Les coûts au km sont des ordres de
  grandeur publics (souterrain 3 à 5 fois l'aérien en 63/90 kV), pas des valeurs EDF. Le tracé
  est droit (× un coefficient de détour) : il ne contourne ni la mer ni les zones protégées.
  Le relief vient de l'API altimétrique de l'IGN : il faut une connexion, et les coordonnées
  des deux extrémités de la ligne y sont envoyées (`relief.actif: false` pour s'en passer).
- **Type des lignes existantes inconnu.** Ni le classeur EDF ni l'open data actuel ne disent si
  une ligne existante est aérienne ou souterraine : EDF a retiré les tracés de ses lignes HTB de
  son portail open data (jeux « HTB aérien / souterrain - Corse » désormais sans données, « afin
  de renforcer la sécurité publique »).
- **Ouvrages ajoutés simplifiés.** Une ligne ajoutée est un tracé droit, sans longueur ni
  capacité ; un poste ajouté n'a ni consommation ni transformateur. Ils servent à tester la
  topologie (N-1, sources isolées), pas un dimensionnement. Les emplacements sont les centres
  des 360 communes de Corse (open data INSEE / IGN), pas des terrains réellement disponibles ;
  le réseau de démonstration, fictif, n'en a pas.
- **Règle « source isolée » minimale.** Une source est refusée isolée si elle n'est plus reliée
  à aucun autre poste ; une source reliée par une seule ligne reste acceptée (elle apparaît
  alors dans l'analyse N-1).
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
- Avec le serveur local lancé, les fonctions de l’application restent disponibles sans Internet.
  La copie de consultation dans le navigateur couvre jusqu’à cinq années civiles de données.
  Elle doit être préparée pendant que le serveur répond, depuis la version compilée sur
  localhost ou en HTTPS. Les simulations, la recherche de réalimentation, les imports et le
  rapport Word utilisent le serveur.
- Le rapport Word est limité à 8 sous-schémas de postes ; pas de version PowerPoint ni HTML.

## Sécurité

- L’API utilise un identifiant partagé et un cookie de session. Les imports peuvent exiger
  un jeton. La copie de consultation est chiffrée dans le navigateur avec la phrase de passe
  choisie lors de sa préparation.
- La politique de contenu autorise les styles en ligne (`'unsafe-inline'`), nécessaires au
  rendu des composants.

## Bonus non réalisés

- Couche open data (portail opendata-corse.edf.fr : production par filière, eCorsicaWatt).
- Serveur MCP pour piloter l'application depuis un assistant IA (sur données anonymisées
  uniquement).

## Planification des travaux

* Chaque journée est évaluée à une heure fixe (`planification.heure_echantillon`) : une
  indisponibilité plus courte que la journée, hors de cette heure, n'est pas vue.
* Le risque compte les anomalies (postes hors tension, risques N-1, secours insuffisants, lignes
  indisponibles) avec les pondérations de `sante_reseau`, qui sont des hypothèses à valider avec
  EDF. Le calcul est dupliqué entre `services/sante.py` (serveur) et `lib/sante.ts` (jauge).
* Une ligne déjà consignée par un chantier programmé n'ajoute aucun risque ce jour-là : le créneau
  recommandé peut donc coïncider avec ce chantier (regrouper les travaux), ce qui est voulu.
* Les travaux sont supposés continus sur toute la durée et sans contrainte de ressources
  (équipes, matériel) ni de saison.
