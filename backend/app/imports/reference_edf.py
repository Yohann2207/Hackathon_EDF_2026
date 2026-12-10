"""Import du classeur de référence fourni par EDF (reseau_et_contraintes_reference.xlsx).

Le classeur décrit un réseau aux identifiants anonymisés (PosteXX). Noms des
feuilles et des colonnes : section ``reference_edf`` de ``config/imports.yaml``.

==========================  =================================================================
Feuille                     Conversion
==========================  =================================================================
postes                      postes du schéma (coordonnées GPS projetées en x, y)
lignes                      lignes « PosteA-PosteB » ; un suffixe _A/_B distingue deux circuits
lignes_dispo_histo          disponibilité horaire (1/0) → périodes historiques indisponibles
evenements_prev             indisponibilités prévues → périodes prévisionnelles
lignes_dispo_prev           contrôle de cohérence avec les événements prévus
lignes_puissance_histo      puissance horaire (MW) → transits
contraintes_texte           textes de contraintes par ligne
contrainte_postes_antenne   consommations hebdomadaires et capacités de reprise hiver / été
==========================  =================================================================

Conventions observées dans le classeur :

* tables horaires « larges » : une colonne d'horodatages, puis une colonne par ligne ;
* une disponibilité inférieure à 0,5 signifie « indisponible » ;
* un événement « 08:00 → 17:00 » marque indisponibles les créneaux horaires de 08:00
  à 17:00 **inclus** ; la période importée est [08:00, 17:00[ (heures de chantier) et
  le contrôle de cohérence tient compte de cette convention.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from backend.app.imports.conversion import detecter_chevauchements
from backend.app.imports.lecteurs import ErreurImport
from backend.app.imports.xlsx import Classeur, Valeur, date_excel
from backend.app.models.config import ConfigReferenceEdf, ConfigReseau
from backend.app.models.domaine import (
    ConsommationPoste,
    ContrainteTexte,
    PeriodeEtat,
    Source,
    Transit,
)

PAS_HORAIRE = timedelta(hours=1)
SEUIL_DISPONIBLE = 0.5
RAYON_TERRE_KM = 6371.0
MARGE_SCHEMA = 60.0
DECALAGE_POSTE_SANS_COORDONNEES = 45.0


@dataclass(frozen=True)
class PosteReference:
    """Poste lu dans le classeur (coordonnées absentes si le poste n'y figure pas)."""

    nom: str
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True)
class LigneReference:
    """Ligne lue dans le classeur, extrémités extraites de son nom."""

    nom: str
    poste_a: str
    poste_b: str


@dataclass
class DonneesReference:
    """Contenu du classeur, converti en objets de l'application."""

    postes: list[PosteReference]
    lignes: list[LigneReference]
    historique: list[PeriodeEtat]
    previsionnel: list[PeriodeEtat]
    transits: list[Transit]
    contraintes_texte: list[ContrainteTexte]
    consommations: list[ConsommationPoste]
    reprises: dict[str, dict[str, float]]
    avertissements: list[str] = field(default_factory=list)


# =============================================================================
# Petits outils de lecture
# =============================================================================


def _cellule(ligne: Sequence[Valeur], rang: int) -> Valeur:
    return ligne[rang] if rang < len(ligne) else None


def _texte(valeur: Valeur) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, float) and valeur.is_integer():
        return str(int(valeur))
    return str(valeur).strip()


def _nombre(valeur: Valeur) -> float | None:
    if valeur is None or valeur == "":
        return None
    try:
        return float(valeur)
    except ValueError:
        return None


def _est_indisponible(valeur: Valeur) -> bool:
    nombre = _nombre(valeur)
    return nombre is not None and nombre < SEUIL_DISPONIBLE


def distance_km(a: PosteReference, b: PosteReference) -> float | None:
    """Distance à vol d'oiseau entre deux postes (formule de haversine)."""
    if None in (a.latitude, a.longitude, b.latitude, b.longitude):
        return None
    lat1, lon1, lat2, lon2 = map(math.radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * RAYON_TERRE_KM * math.asin(math.sqrt(h))


# =============================================================================
# Lecture du classeur
# =============================================================================


class LecteurReference:
    """Lit le classeur de référence, feuille par feuille.

    ``renommages`` remplace des noms de postes partout où ils apparaissent (postes,
    noms de lignes, en-têtes des tables horaires) : utile pour anonymiser un nom resté
    en clair, par exemple ``{"NOM_REEL": "Poste99"}``.
    """

    def __init__(
        self,
        contenu: bytes,
        parametres: ConfigReferenceEdf,
        etat_indisponible: str,
        renommages: Mapping[str, str] | None = None,
    ) -> None:
        self._classeur = Classeur(contenu)
        self._parametres = parametres
        self._etat = etat_indisponible
        self._renommages = dict(renommages or {})
        self.avertissements: list[str] = []

    # --- Noms -----------------------------------------------------------------------------

    def _poste(self, nom: str) -> str:
        return self._renommages.get(nom, nom)

    def _decouper_ligne(self, nom: str) -> LigneReference:
        """« PosteA-PosteB_A » → ligne renommée et ses deux extrémités."""
        separateur = self._parametres.separateur_postes
        suffixe = next((s for s in self._parametres.suffixes_circuits if nom.endswith(s)), "")
        extremites = nom[: len(nom) - len(suffixe)].split(separateur)
        if len(extremites) != 2 or not all(extremites):
            raise ErreurImport(
                f"Nom de ligne inattendu : {nom!r} (attendu : PosteA{separateur}PosteB)."
            )
        poste_a, poste_b = (self._poste(e) for e in extremites)
        return LigneReference(f"{poste_a}{separateur}{poste_b}{suffixe}", poste_a, poste_b)

    def _ligne(self, nom: str) -> str:
        return self._decouper_ligne(nom).nom

    def _index_colonnes(self, feuille: str, en_tete: Sequence[Valeur], *noms: str) -> list[int]:
        colonnes = [_texte(v) for v in en_tete]
        if manquantes := [nom for nom in noms if nom not in colonnes]:
            raise ErreurImport(
                f"Feuille « {feuille} » : colonnes absentes : {', '.join(manquantes)}.",
                [f"Colonnes trouvées : {', '.join(c for c in colonnes if c)}."],
            )
        return [colonnes.index(nom) for nom in noms]

    def _table(self, feuille: str) -> list[list[Valeur]]:
        table = self._classeur.table(feuille)
        if not table:
            raise ErreurImport(f"Feuille « {feuille} » vide.")
        return table

    def _table_large(self, feuille: str) -> tuple[list[str], list[tuple[datetime, list[Valeur]]]]:
        """Table horaire « large » : (identifiants des lignes, [(horodatage, valeurs)])."""
        table = self._table(feuille)
        lignes = [self._ligne(_texte(v)) for v in table[0][1:]]
        mesures = [
            (date_excel(horodatage), valeurs[1:])
            for valeurs in table[1:]
            if (horodatage := _nombre(_cellule(valeurs, 0))) is not None
        ]
        return lignes, mesures

    # --- Feuilles -------------------------------------------------------------------------

    def postes(self) -> list[PosteReference]:
        """Feuille des postes : nom, latitude, longitude."""
        feuille, colonnes = self._parametres.feuilles.postes, self._parametres.colonnes
        table = self._table(feuille)
        rang_nom, rang_lat, rang_lon = self._index_colonnes(
            feuille, table[0], colonnes.nom, colonnes.latitude, colonnes.longitude
        )
        return [
            PosteReference(
                nom=self._poste(_texte(_cellule(ligne, rang_nom))),
                latitude=_nombre(_cellule(ligne, rang_lat)),
                longitude=_nombre(_cellule(ligne, rang_lon)),
            )
            for ligne in table[1:]
            if _texte(_cellule(ligne, rang_nom))
        ]

    def lignes(self) -> list[LigneReference]:
        """Feuille des lignes : un nom par ligne."""
        feuille = self._parametres.feuilles.lignes
        table = self._table(feuille)
        (rang_nom,) = self._index_colonnes(feuille, table[0], self._parametres.colonnes.nom)
        return [
            self._decouper_ligne(_texte(_cellule(ligne, rang_nom)))
            for ligne in table[1:]
            if _texte(_cellule(ligne, rang_nom))
        ]

    def periodes_indisponibilite(self, feuille: str, source: Source) -> list[PeriodeEtat]:
        """Disponibilité horaire → une période par suite d'heures indisponibles."""
        lignes, mesures = self._table_large(feuille)
        if not mesures:
            return []
        fin_des_donnees = mesures[-1][0] + PAS_HORAIRE
        periodes: list[PeriodeEtat] = []
        for rang, ligne_id in enumerate(lignes):
            debut: datetime | None = None
            for instant, valeurs in mesures:
                indisponible = _est_indisponible(_cellule(valeurs, rang))
                if indisponible and debut is None:
                    debut = instant
                elif not indisponible and debut is not None:
                    periodes.append(self._periode_horaire(ligne_id, debut, instant, source))
                    debut = None
            if debut is not None:
                periodes.append(self._periode_horaire(ligne_id, debut, fin_des_donnees, source))
        return periodes

    def _periode_horaire(
        self, ligne_id: str, debut: datetime, fin: datetime, source: Source
    ) -> PeriodeEtat:
        heures = round((fin - debut) / PAS_HORAIRE)
        return PeriodeEtat(
            ligne_id=ligne_id,
            debut=debut,
            fin=fin,
            etat=self._etat,
            annotation=f"Indisponibilité de {heures} h (disponibilité horaire)",
            source=source,
        )

    def evenements_prevus(self) -> list[PeriodeEtat]:
        """Feuille des événements : une période prévisionnelle par indisponibilité prévue."""
        feuille, colonnes = self._parametres.feuilles.evenements_prevus, self._parametres.colonnes
        table = self._table(feuille)
        rang_nom, rang_debut, rang_fin, rang_duree = self._index_colonnes(
            feuille,
            table[0],
            colonnes.nom,
            colonnes.debut_evenement,
            colonnes.fin_evenement,
            colonnes.duree_evenement,
        )
        periodes: list[PeriodeEtat] = []
        for numero, ligne in enumerate(table[1:], start=1):
            nom = _texte(_cellule(ligne, rang_nom))
            debut, fin = _nombre(_cellule(ligne, rang_debut)), _nombre(_cellule(ligne, rang_fin))
            if not nom or debut is None or fin is None:
                continue
            reference = f"EVT-{numero:03d}"
            periode_debut, periode_fin = date_excel(debut), date_excel(fin)
            if periode_fin <= periode_debut:
                self.avertissements.append(f"{reference} ({nom}) : fin avant début, ignoré.")
                continue
            duree = _nombre(_cellule(ligne, rang_duree))
            creneaux = (periode_fin - periode_debut) / PAS_HORAIRE + 1
            if duree is not None and abs(duree - creneaux) > 0.01:
                self.avertissements.append(
                    f"{reference} ({nom}) : durée annoncée {duree:g} h, "
                    f"mais {creneaux:g} créneaux horaires entre le début et la fin."
                )
            periodes.append(
                PeriodeEtat(
                    ligne_id=self._ligne(nom),
                    debut=periode_debut,
                    fin=periode_fin,
                    etat=self._etat,
                    annotation=f"Indisponibilité prévue ({duree:g} h)" if duree else None,
                    reference=reference,
                    source=Source.PREVISIONNEL,
                )
            )
        return periodes

    def verifier_coherence(self, evenements: Sequence[PeriodeEtat], feuille: str) -> list[str]:
        """Compare les événements prévus à la disponibilité horaire prévue, dans les deux sens."""
        lignes, mesures = self._table_large(feuille)
        rang_ligne = {ligne: rang for rang, ligne in enumerate(lignes)}
        constats: list[str] = []

        couverts: dict[str, set[datetime]] = {}
        for evenement in evenements:
            creneaux = couverts.setdefault(evenement.ligne_id, set())
            instant = evenement.debut
            while evenement.fin is not None and instant <= evenement.fin:  # fin incluse
                creneaux.add(instant)
                instant += PAS_HORAIRE
            if evenement.ligne_id not in rang_ligne:
                constats.append(
                    f"{evenement.reference} : ligne {evenement.ligne_id} absente de « {feuille} »."
                )

        horodatages = {instant for instant, _ in mesures}
        for ligne_id, rang in rang_ligne.items():
            indisponibles = {
                instant
                for instant, valeurs in mesures
                if _est_indisponible(_cellule(valeurs, rang))
            }
            prevus = couverts.get(ligne_id, set()) & horodatages
            if disponibles := sorted(prevus - indisponibles):
                constats.append(
                    f"{ligne_id} : {len(disponibles)} h prévues indisponibles par un événement "
                    f"mais disponibles dans « {feuille} » (dès le {disponibles[0]:%d/%m/%Y %H:%M})."
                )
            if orphelins := sorted(indisponibles - prevus):
                constats.append(
                    f"{ligne_id} : {len(orphelins)} h indisponibles dans « {feuille} » sans "
                    f"événement correspondant (dès le {orphelins[0]:%d/%m/%Y %H:%M})."
                )
        return constats

    def transits(self) -> list[Transit]:
        """Puissance horaire (format large) → mesures de transit."""
        lignes, mesures = self._table_large(self._parametres.feuilles.transits)
        return [
            Transit(ligne_id=ligne_id, horodatage=instant, valeur_mw=round(valeur, 2))
            for instant, valeurs in mesures
            for rang, ligne_id in enumerate(lignes)
            if (valeur := _nombre(_cellule(valeurs, rang))) is not None
        ]

    def contraintes_texte(self) -> list[ContrainteTexte]:
        """Textes de contraintes : ligne, numéro, texte."""
        feuille, colonnes = self._parametres.feuilles.contraintes_texte, self._parametres.colonnes
        table = self._table(feuille)
        rang_ligne, rang_numero, rang_texte = self._index_colonnes(
            feuille,
            table[0],
            colonnes.ligne_contrainte,
            colonnes.numero_contrainte,
            colonnes.texte_contrainte,
        )
        contraintes: list[ContrainteTexte] = []
        for position, ligne in enumerate(table[1:], start=1):
            nom, texte = _texte(_cellule(ligne, rang_ligne)), _texte(_cellule(ligne, rang_texte))
            if not nom or not texte:
                continue
            numero = _nombre(_cellule(ligne, rang_numero))
            contraintes.append(
                ContrainteTexte(
                    ligne_id=self._ligne(nom),
                    numero=int(numero) if numero is not None else position,
                    texte=texte,
                )
            )
        return contraintes

    def consommations(self) -> tuple[list[ConsommationPoste], dict[str, dict[str, float]]]:
        """Matrice des postes : consommations par semaine et reprises hiver / été."""
        reperes = self._parametres.matrice_consommations
        table = self._table(self._parametres.feuilles.consommations)

        def ligne_excel(numero: int) -> list[Valeur]:
            return table[numero - 1] if numero <= len(table) else []

        postes = {
            rang: self._poste(_texte(valeur))
            for rang, valeur in enumerate(ligne_excel(reperes.ligne_postes))
            if rang > 0 and _texte(valeur)
        }
        reprises: dict[str, dict[str, float]] = {}
        for saison, numero in (
            ("hiver", reperes.ligne_reprise_hiver),
            ("ete", reperes.ligne_reprise_ete),
        ):
            valeurs = ligne_excel(numero)
            for rang, poste in postes.items():
                if (reprise := _nombre(_cellule(valeurs, rang))) is not None:
                    reprises.setdefault(poste, {})[saison] = reprise

        consommations: list[ConsommationPoste] = []
        for ligne in table[reperes.premiere_ligne_semaines - 1 :]:
            semaine = _nombre(_cellule(ligne, 0))
            if semaine is None or not 1 <= semaine <= 53:
                continue
            for rang, poste in postes.items():
                if (valeur := _nombre(_cellule(ligne, rang))) is not None:
                    consommations.append(
                        ConsommationPoste(
                            poste_id=poste, semaine=int(semaine), valeur_mw=round(valeur, 2)
                        )
                    )
        return consommations, reprises

    # --- Ensemble -------------------------------------------------------------------------

    def lire(self) -> DonneesReference:
        """Lit toutes les feuilles et contrôle leur cohérence."""
        feuilles = self._parametres.feuilles
        postes = self.postes()
        lignes = self.lignes()
        connus = {poste.nom for poste in postes}
        for ligne in lignes:
            for extremite in (ligne.poste_a, ligne.poste_b):
                if extremite not in connus:
                    connus.add(extremite)
                    postes.append(PosteReference(nom=extremite))
                    self.avertissements.append(
                        f"Poste {extremite} (ligne {ligne.nom}) absent de la feuille "
                        f"« {feuilles.postes} » : ajouté sans coordonnées."
                    )

        previsionnel = self.evenements_prevus()
        self.avertissements += self.verifier_coherence(previsionnel, feuilles.disponibilite_prevue)
        self.avertissements += detecter_chevauchements(previsionnel)
        consommations, reprises = self.consommations()
        return DonneesReference(
            postes=postes,
            lignes=lignes,
            historique=self.periodes_indisponibilite(
                feuilles.disponibilite_historique, Source.HISTORIQUE
            ),
            previsionnel=previsionnel,
            transits=self.transits(),
            contraintes_texte=self.contraintes_texte(),
            consommations=consommations,
            reprises=reprises,
            avertissements=self.avertissements,
        )


def lire_reference(
    contenu: bytes,
    parametres: ConfigReferenceEdf,
    renommages: Mapping[str, str] | None = None,
) -> DonneesReference:
    """Lit le classeur de référence EDF et renvoie son contenu converti."""
    return LecteurReference(contenu, parametres, parametres.etat_indisponible, renommages).lire()


# =============================================================================
# Génération de la topologie (contenu d'un reseau.yaml)
# =============================================================================


def projeter(postes: Sequence[PosteReference], hauteur: float) -> dict[str, tuple[float, float]]:
    """Projection équirectangulaire des coordonnées GPS sur le schéma (y vers le bas)."""
    situes = [p for p in postes if p.latitude is not None and p.longitude is not None]
    if not situes:
        return {}
    latitudes = [p.latitude for p in situes if p.latitude is not None]
    longitudes = [p.longitude for p in situes if p.longitude is not None]
    lat_min, lat_max, lon_min = min(latitudes), max(latitudes), min(longitudes)
    echelle = hauteur / ((lat_max - lat_min) or 1.0)
    correction = math.cos(math.radians((lat_min + lat_max) / 2))
    return {
        p.nom: (
            round(MARGE_SCHEMA + (p.longitude - lon_min) * correction * echelle, 1),
            round(MARGE_SCHEMA + (lat_max - p.latitude) * echelle, 1),
        )
        for p in situes
        if p.latitude is not None and p.longitude is not None
    }


def deviner_sources(donnees: DonneesReference) -> list[str]:
    """Hypothèse par défaut : les postes absents de la matrice des consommations sont
    des sources (production, interconnexion). À confirmer avec EDF."""
    consommateurs = {c.poste_id for c in donnees.consommations}
    return sorted(p.nom for p in donnees.postes if p.nom not in consommateurs)


def construire_reseau(
    donnees: DonneesReference,
    parametres: ConfigReferenceEdf,
    modele: ConfigReseau,
    *,
    nom: str,
    sources: Collection[str],
    type_source: str = "centrale",
    type_consommateur: str = "poste_source",
    type_autre: str = "poste_htb",
) -> dict[str, object]:
    """Contenu d'un reseau.yaml décrivant le réseau du classeur.

    Les catalogues (types de postes, niveaux de tension) sont repris de ``modele``.
    Un poste sans coordonnées est placé à côté de son premier voisin.
    """
    positions = projeter(donnees.postes, parametres.hauteur_schema)
    decalage = DECALAGE_POSTE_SANS_COORDONNEES
    for ligne in donnees.lignes:  # postes sans coordonnées : à côté d'un voisin situé
        for poste, voisin in ((ligne.poste_a, ligne.poste_b), (ligne.poste_b, ligne.poste_a)):
            if poste not in positions and voisin in positions:
                x, y = positions[voisin]
                positions[poste] = (x + decalage, y + decalage)
    milieu_x = statistics.median(x for x, _ in positions.values()) if positions else 0.0
    consommateurs = {c.poste_id for c in donnees.consommations}
    par_nom = {poste.nom: poste for poste in donnees.postes}

    def type_poste(nom_poste: str) -> str:
        if nom_poste in sources:
            return type_source
        return type_consommateur if nom_poste in consommateurs else type_autre

    postes = []
    for poste in donnees.postes:
        x, y = positions.get(poste.nom, (MARGE_SCHEMA, MARGE_SCHEMA))
        description: dict[str, object] = {
            "id": poste.nom,
            "nom": poste.nom,
            "type": type_poste(poste.nom),
            "tension_kv": parametres.tension_kv,
            "x": x,
            "y": y,
            "etiquette": "gauche" if x < milieu_x else "droite",
        }
        if poste.latitude is not None and poste.longitude is not None:
            description |= {"latitude": poste.latitude, "longitude": poste.longitude}
        if reprise := donnees.reprises.get(poste.nom):
            description["reprise_mw"] = reprise
        postes.append(description)

    lignes = []
    for ligne in donnees.lignes:
        description = {
            "id": ligne.nom,
            "nom": ligne.nom,
            "poste_a": ligne.poste_a,
            "poste_b": ligne.poste_b,
            "tension_kv": parametres.tension_kv,
        }
        if (longueur := distance_km(par_nom[ligne.poste_a], par_nom[ligne.poste_b])) is not None:
            description["longueur_km"] = round(max(longueur, 0.1), 1)
        lignes.append(description)

    niveaux = {kv: niveau.model_dump() for kv, niveau in modele.niveaux_tension.items()}
    niveaux.setdefault(
        parametres.tension_kv, {"libelle": f"{parametres.tension_kv} kV", "epaisseur": 3}
    )
    return {
        "nom": nom,
        "types_postes": {cle: t.model_dump() for cle, t in modele.types_postes.items()},
        "niveaux_tension": niveaux,
        "ecart_lignes_paralleles": modele.ecart_lignes_paralleles,
        "postes": postes,
        "lignes": lignes,
        "transformateurs": [],
    }
