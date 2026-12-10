"""Relief le long d'un tracé : API de calcul altimétrique de la Géoplateforme IGN.

``elevationLine`` renvoie le profil entre deux points et le dénivelé cumulé (montées et
descentes). Seules les coordonnées des deux extrémités sont envoyées. Les réponses réussies
sont gardées en mémoire ; un échec (hors connexion, service indisponible) n'est pas mémorisé :
le relief est inconnu pour cette fois, l'estimation le signale, et l'appel suivant réessaie.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

from backend.app.models.config import ParametresRelief

journal = logging.getLogger(__name__)

Point = tuple[float, float]  # (longitude, latitude)


@dataclass(frozen=True)
class ProfilRelief:
    """Dénivelés cumulés (m) le long du tracé, et altitude maximale atteinte."""

    denivele_positif_m: float
    denivele_negatif_m: float
    altitude_max_m: float

    @property
    def denivele_cumule_m(self) -> float:
        return self.denivele_positif_m + self.denivele_negatif_m


#: Altitude renvoyée par l'IGN quand il n'a pas de donnée (en mer, notamment).
ALTITUDE_SANS_DONNEE = -99999.0


def profil_depuis_altitudes(altitudes: list[float]) -> ProfilRelief:
    """Dénivelés cumulés d'un profil, en ignorant les points sans donnée (en mer).

    Le total ``height_differences`` de l'API compte ces points (-99 999 m) : on le recalcule.
    """
    valides = [z for z in altitudes if z > ALTITUDE_SANS_DONNEE + 1]
    montees = [b - a for a, b in pairwise(valides) if b > a]
    descentes = [a - b for a, b in pairwise(valides) if b < a]
    return ProfilRelief(
        denivele_positif_m=sum(montees),
        denivele_negatif_m=sum(descentes),
        altitude_max_m=max(valides, default=0.0),
    )


#: Profils déjà obtenus : (url, ressource, échantillons, coordonnées) → profil.
_CACHE: dict[tuple[object, ...], ProfilRelief] = {}
_TAILLE_MAX_CACHE = 1024

#: Fournisseur de profil : (départ, arrivée) → profil, ou None si indisponible.
FournisseurRelief = Callable[[Point, Point], ProfilRelief | None]


def fournisseur_ign(parametres: ParametresRelief) -> FournisseurRelief:
    """Fournisseur qui interroge l'API IGN (avec cache), ou qui ne renvoie rien s'il est inactif."""
    if not parametres.actif:
        return lambda _a, _b: None

    def profil(a: Point, b: Point) -> ProfilRelief | None:
        coordonnees = tuple(round(v, 5) for v in (*a, *b))
        cle = (parametres.url, parametres.ressource, parametres.echantillons, *coordonnees)
        if (connu := _CACHE.get(cle)) is not None:
            return connu
        resultat = _profil_ign(*coordonnees, parametres)
        if resultat is not None and len(_CACHE) < _TAILLE_MAX_CACHE:
            _CACHE[cle] = resultat
        return resultat

    return profil


def _profil_ign(
    lon_a: float, lat_a: float, lon_b: float, lat_b: float, parametres: ParametresRelief
) -> ProfilRelief | None:
    requete = {
        "lon": f"{lon_a}|{lon_b}",
        "lat": f"{lat_a}|{lat_b}",
        "resource": parametres.ressource,
        "delimiter": "|",
        "indent": "false",
        "measures": "false",
        "zonly": "false",
        "profile_mode": "simple",
        "sampling": str(parametres.echantillons),
    }
    url = f"{parametres.url}?{urllib.parse.urlencode(requete)}"
    try:
        demande = urllib.request.Request(url, headers={"User-Agent": "htb-corse-prototype"})
        with urllib.request.urlopen(demande, timeout=parametres.delai_s) as reponse:
            corps = json.load(reponse)
        return profil_depuis_altitudes([float(p["z"]) for p in corps["elevations"]])
    except (OSError, ValueError, KeyError, TypeError) as erreur:
        journal.warning("Relief indisponible (%s) : %s", parametres.url, erreur)
        return None
