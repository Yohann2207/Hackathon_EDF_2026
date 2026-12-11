"""Télécharge le relief et la photographie aérienne de la Corse (Géoplateforme IGN).

Sources (Licence Ouverte) :

* **altitudes** : API altimétrique https://data.geopf.fr/altimetrie (RGE ALTI®), interrogée
  en POST par paquets de points ; grille régulière (longitude, latitude), 0 en mer ;
* **photographie aérienne** : orthophotos BD ORTHO® (service WMS de la Géoplateforme),
  assemblées en une image JPEG sur **la même emprise** que la grille : l'image se drape
  directement sur le relief de la vue 3D.

Usage (depuis la racine du dépôt) :
    python scripts/telecharger_relief_corse.py
    python scripts/telecharger_relief_corse.py --pas 0.005   # plus fin (plus long)
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.chemins import RACINE_DEPOT

API = "https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevation.json"
RESSOURCE = "ign_rge_alti_wld"
#: Emprise de la Corse (longitude min, latitude min, longitude max, latitude max).
EMPRISE = (8.50, 41.33, 9.62, 43.04)
PAS_DEFAUT = 0.0075  # degrés (≈ 600 m en longitude, 830 m en latitude)
POINTS_PAR_REQUETE = 5000
SANS_DONNEE = -99999.0
DELAI_S = 120
SORTIE_DEFAUT = RACINE_DEPOT / "data" / "opendata" / "relief_corse.json"
WMS = "https://data.geopf.fr/wms-r"
COUCHE_ORTHO = "ORTHOIMAGERY.ORTHOPHOTOS"
#: Taille d'un morceau d'orthophoto (le service refuse les images trop grandes).
LARGEUR_MORCEAU = 2048
MORCEAUX = 2  # 2 × 2 morceaux → image de 4096 px de large
QUALITE_JPEG = 82


def altitudes(points: list[tuple[float, float]]) -> list[float]:
    """Altitude de chaque point (longitude, latitude), en une requête POST."""
    corps = {
        "lon": "|".join(f"{x:.5f}" for x, _ in points),
        "lat": "|".join(f"{y:.5f}" for _, y in points),
        "resource": RESSOURCE,
        "delimiter": "|",
        "zonly": "true",
        "indent": "false",
    }
    requete = urllib.request.Request(
        API,
        data=json.dumps(corps).encode(),
        headers={"User-Agent": "htb-corse-prototype", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(requete, timeout=DELAI_S) as reponse:
        return [float(z) for z in json.load(reponse)["elevations"]]


def orthophoto(sortie: Path) -> None:
    """Assemble l'orthophoto de l'emprise en MORCEAUX × MORCEAUX requêtes WMS."""
    from PIL import Image  # Pillow, déjà installé avec matplotlib

    lon_min, lat_min, lon_max, lat_max = EMPRISE
    hauteur_morceau = round(LARGEUR_MORCEAU * (lat_max - lat_min) / (lon_max - lon_min))
    image = Image.new("RGB", (LARGEUR_MORCEAU * MORCEAUX, hauteur_morceau * MORCEAUX))
    d_lon, d_lat = (lon_max - lon_min) / MORCEAUX, (lat_max - lat_min) / MORCEAUX
    for ligne in range(MORCEAUX):  # du nord au sud
        for colonne in range(MORCEAUX):
            nord = lat_max - ligne * d_lat
            ouest = lon_min + colonne * d_lon
            # WMS 1.3.0 en EPSG:4326 : emprise dans l'ordre latitude, longitude.
            parametres = {
                "SERVICE": "WMS",
                "VERSION": "1.3.0",
                "REQUEST": "GetMap",
                "LAYERS": COUCHE_ORTHO,
                "STYLES": "",
                "CRS": "EPSG:4326",
                "BBOX": f"{nord - d_lat},{ouest},{nord},{ouest + d_lon}",
                "WIDTH": str(LARGEUR_MORCEAU),
                "HEIGHT": str(hauteur_morceau),
                "FORMAT": "image/jpeg",
            }
            url = f"{WMS}?{urllib.parse.urlencode(parametres)}"
            requete = urllib.request.Request(url, headers={"User-Agent": "htb-corse-prototype"})
            with urllib.request.urlopen(requete, timeout=DELAI_S) as reponse:
                morceau = Image.open(io.BytesIO(reponse.read())).convert("RGB")
            image.paste(morceau, (colonne * LARGEUR_MORCEAU, ligne * hauteur_morceau))
            print(f"  orthophoto : morceau {ligne * MORCEAUX + colonne + 1} / {MORCEAUX**2}")
    image.save(sortie, "JPEG", quality=QUALITE_JPEG, optimize=True, progressive=True)
    print(f"Orthophoto {image.width} × {image.height} → {sortie}")


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyseur.add_argument("--pas", type=float, default=PAS_DEFAUT, help="pas de la grille (°)")
    analyseur.add_argument("--sortie", type=Path, default=SORTIE_DEFAUT)
    analyseur.add_argument(
        "--ortho-seulement", action="store_true", help="ne télécharger que l'orthophoto"
    )
    options = analyseur.parse_args()
    fichier_ortho = options.sortie.with_name("ortho_corse.jpg")
    if options.ortho_seulement:
        orthophoto(fichier_ortho)
        return 0

    lon_min, lat_min, lon_max, lat_max = EMPRISE
    nx = round((lon_max - lon_min) / options.pas) + 1
    ny = round((lat_max - lat_min) / options.pas) + 1
    # Ligne par ligne, du nord au sud (comme une image), d'ouest en est.
    grille = [
        (lon_min + i * options.pas, lat_max - j * options.pas) for j in range(ny) for i in range(nx)
    ]
    valeurs: list[int] = []
    for debut in range(0, len(grille), POINTS_PAR_REQUETE):
        paquet = grille[debut : debut + POINTS_PAR_REQUETE]
        valeurs += [max(0, round(z)) if z > SANS_DONNEE + 1 else 0 for z in altitudes(paquet)]
        print(f"  {len(valeurs)} / {len(grille)} points")

    contenu = {
        "attribution": "IGN RGE ALTI® via la Géoplateforme · Licence Ouverte",
        "source": API,
        "longitude_min": lon_min,
        "latitude_max": lat_max,
        "pas_degres": options.pas,
        # Emprise exacte de l'orthophoto (ortho_corse.jpg), pour la draper sur le relief.
        "emprise_orthophoto": list(EMPRISE),
        "nx": nx,
        "ny": ny,
        "altitudes_m": valeurs,
    }
    options.sortie.parent.mkdir(parents=True, exist_ok=True)
    options.sortie.write_text(json.dumps(contenu, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Grille {nx} × {ny}, point haut {max(valeurs)} m → {options.sortie}")
    orthophoto(fichier_ortho)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
