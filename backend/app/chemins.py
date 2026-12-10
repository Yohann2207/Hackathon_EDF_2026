"""Chemins de référence du dépôt.

Toutes les commandes se lancent depuis la racine du dépôt, mais les chemins sont
calculés à partir de ce fichier pour ne pas dépendre du dossier courant.
"""

from pathlib import Path

#: Racine du dépôt (dossier contenant backend/, config/, data/…).
RACINE_DEPOT: Path = Path(__file__).resolve().parents[2]

#: Dossier de configuration par défaut (surchargeable par HTB_CONFIG_DIR).
DOSSIER_CONFIG_DEFAUT: Path = RACINE_DEPOT / "config"

#: Dossier du jeu de données de démonstration anonymisé.
DOSSIER_DEMO: Path = RACINE_DEPOT / "data" / "demo"
