"""Codes HTTP utilisés par l'API.

Valeurs numériques plutôt que les noms de ``fastapi.status`` : certains noms
(422, 413) ont changé d'une version de Starlette à l'autre.
"""

CREE = 201
SANS_CONTENU = 204
NON_AUTORISE = 401
INTROUVABLE = 404
TROP_VOLUMINEUX = 413
TYPE_NON_SUPPORTE = 415
DONNEES_INVALIDES = 422
