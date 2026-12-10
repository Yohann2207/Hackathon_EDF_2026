"""Import de fichiers (historique des états, programme des travaux, transits).

Organisation :

* :mod:`lecteurs` — un lecteur (adaptateur) par type de fichier, piloté par
  ``config/imports.yaml`` (noms de colonnes, séparateur, format de date…) ;
* :mod:`conversion` — contrôle et conversion des valeurs en objets métier ;
* :mod:`service` — enchaînement complet et enregistrement en base.
"""

from backend.app.imports.lecteurs import ErreurImport

__all__ = ["ErreurImport"]
