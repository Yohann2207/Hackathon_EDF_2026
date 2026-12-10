"""Import du classeur de référence fourni par EDF (reseau_et_contraintes_reference.xlsx).

Le classeur décrit un réseau aux identifiants anonymisés (PosteXX). Noms des
feuilles et des colonnes : section ``reference_edf`` de ``config/imports.yaml``.

==========================  =================================================================
Feuille                     Conversion
==========================  =================================================================
postes                      postes du schéma (coordonnées GPS projetées en x, y)
lignes                      lignes « PosteA-PosteB » ; un suffixe _A/_B distingue deux circuits
lignes_dispo_histo          disponibilité horaire (1/0) → périodes historiques indisponibles
evenements_prev             dates et références des événements prévus
lignes_dispo_prev           disponibilité horaire (1/0) → périodes prévisionnelles
lignes_puissance_histo      puissance horaire (MW) → transits
contraintes_texte           textes de contraintes par ligne
contrainte_postes_antenne   consommations hebdomadaires et capacités de reprise hiver / été
==========================  =================================================================

Conventions observées dans le classeur :

* tables horaires « larges » : une colonne d'horodatages, puis une colonne par ligne ;
* une disponibilité inférieure à 0,5 signifie « indisponible » ;
* un événement « 08:00 → 17:00 » marque indisponibles les créneaux horaires de 08:00
  à 17:00 **inclus**. La période horaire se termine donc à 18:00, tandis que
  l'annotation conserve l'heure de fin annoncée de l'événement.
"""

from __future__ import annotations

import math
import statistics
import unicodedata
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any

from backend.app.imports.cartographie import (
    Lieu,
    Point,
    Projection,
    ecarter_positions,
    lire_contour,
    lire_lieux,
)
from backend.app.imports.conversion import detecter_chevauchements
from backend.app.imports.lecteurs import ErreurImport
from backend.app.imports.xlsx import Classeur, Valeur, date_excel
from backend.app.models.config import (
    ConfigReferenceEdf,
    ConfigReseau,
    CouvertureReference,
    FondCarte,
    PlageReference,
)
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
MesuresHoraires = list[tuple[datetime, list[Valeur]]]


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
    couverture: CouvertureReference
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


def _plages_couvertes(mesures: MesuresHoraires, nombre_lignes: int) -> list[PlageReference]:
    """Rassemble les heures où la disponibilité de toutes les lignes est renseignée."""
    bornes: list[tuple[datetime, datetime]] = []
    for instant, valeurs in mesures:
        if len(valeurs) != nombre_lignes or not all(_nombre(v) in (0, 1) for v in valeurs):
            continue
        fin = instant + PAS_HORAIRE
        if bornes and bornes[-1][1] == instant:
            bornes[-1] = (bornes[-1][0], fin)
        else:
            bornes.append((instant, fin))
    return [PlageReference(debut=debut, fin=fin) for debut, fin in bornes]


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
    noms de lignes, en-têtes des tables horaires, texte des contraintes) : utile pour
    anonymiser un nom resté en clair, par exemple ``{"NOM_REEL": "Poste99"}``.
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

    def _anonymiser_texte(self, texte: str) -> str:
        """Applique les renommages à un texte libre (le nom réel peut y être cité)."""
        for ancien, nouveau in self._renommages.items():
            texte = texte.replace(ancien, nouveau)
        return texte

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

    def _table_large(self, feuille: str) -> tuple[list[str], MesuresHoraires]:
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

    def periodes_indisponibilite(
        self, lignes: Sequence[str], mesures: MesuresHoraires, source: Source
    ) -> list[PeriodeEtat]:
        """Disponibilité horaire → une période par suite d'heures indisponibles."""
        if not mesures:
            return []
        fin_des_donnees = mesures[-1][0] + PAS_HORAIRE
        periodes: list[PeriodeEtat] = []
        for rang, ligne_id in enumerate(lignes):
            debut: datetime | None = None
            creneau_suivant = mesures[0][0]
            for instant, valeurs in mesures:
                # Deux heures séparées par une lacune appartiennent à deux périodes.
                if debut is not None and instant != creneau_suivant:
                    periodes.append(self._periode_horaire(ligne_id, debut, creneau_suivant, source))
                    debut = None
                creneau_suivant = instant + PAS_HORAIRE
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

    def verifier_coherence(
        self,
        evenements: Sequence[PeriodeEtat],
        feuille: str,
        lignes: Sequence[str],
        mesures: MesuresHoraires,
    ) -> list[str]:
        """Compare les événements prévus à la disponibilité horaire prévue, dans les deux sens."""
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
                    texte=self._anonymiser_texte(texte),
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

        evenements = self.evenements_prevus()
        lignes_prev, mesures_prev = self._table_large(feuilles.disponibilite_prevue)
        self.avertissements += self.verifier_coherence(
            evenements, feuilles.disponibilite_prevue, lignes_prev, mesures_prev
        )
        self.avertissements += detecter_chevauchements(evenements)
        par_creneau = {
            (p.ligne_id, p.debut, p.fin + PAS_HORAIRE): p for p in evenements if p.fin is not None
        }
        previsionnel = self.periodes_indisponibilite(lignes_prev, mesures_prev, Source.PREVISIONNEL)
        for rang, periode in enumerate(previsionnel):
            creneau = (periode.ligne_id, periode.debut, periode.fin)
            evenement = par_creneau.get(creneau)
            if evenement is not None and evenement.fin is not None:
                previsionnel[rang] = periode.model_copy(
                    update={
                        "reference": evenement.reference,
                        "annotation": (
                            f"{periode.annotation} · fin annoncée à {evenement.fin:%H:%M}"
                        ),
                    }
                )
        consommations, reprises = self.consommations()
        lignes_histo, mesures_histo = self._table_large(feuilles.disponibilite_historique)
        noms_lignes = {ligne.nom for ligne in lignes}
        couverture: CouvertureReference = {"historique": [], "previsionnel": []}
        if len(lignes_histo) == len(noms_lignes) and set(lignes_histo) == noms_lignes:
            couverture["historique"] = _plages_couvertes(mesures_histo, len(noms_lignes))
        if len(lignes_prev) == len(noms_lignes) and set(lignes_prev) == noms_lignes:
            couverture["previsionnel"] = _plages_couvertes(mesures_prev, len(noms_lignes))
        return DonneesReference(
            postes=postes,
            lignes=lignes,
            historique=self.periodes_indisponibilite(
                lignes_histo, mesures_histo, Source.HISTORIQUE
            ),
            previsionnel=previsionnel,
            transits=self.transits(),
            contraintes_texte=self.contraintes_texte(),
            consommations=consommations,
            reprises=reprises,
            couverture=couverture,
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


def projeter(
    postes: Sequence[PosteReference], parametres: ConfigReferenceEdf
) -> tuple[dict[str, Point], FondCarte | None, list[tuple[Lieu, Point]], Projection | None]:
    """Projette ensemble les postes renseignés, le contour et les emplacements candidats.

    Le cadrage ne dépend que des postes et du contour ; les emplacements sont projetés
    dans le même repère. La projection est renvoyée pour y placer d'autres données (réseau
    HTA de l'open data, par exemple).
    """
    gps = {
        p.nom: (p.longitude, p.latitude)
        for p in postes
        if p.latitude is not None and p.longitude is not None
    }
    contour = lire_contour(parametres.fond_geographique) if parametres.fond_geographique else None
    points = list(gps.values())
    if contour is not None:
        points.extend(
            point for polygone in contour.polygones for anneau in polygone for point in anneau
        )
    if not points:
        return {}, None, [], None
    projection = Projection.cadrer(points, parametres.hauteur_schema, MARGE_SCHEMA)
    positions = {nom: projection.projeter(*point) for nom, point in gps.items()}
    chemin_lieux = parametres.emplacements_geographiques
    lieux = lire_lieux(chemin_lieux) if chemin_lieux else []
    emplacements = [(lieu, projection.projeter(*lieu.position)) for lieu in lieux]
    if contour is None:
        return positions, None, emplacements, projection
    fond = FondCarte(
        attribution=contour.attribution,
        source=contour.source,
        polygones=[
            [[projection.projeter(*point) for point in anneau] for anneau in polygone]
            for polygone in contour.polygones
        ],
    )
    return positions, fond, emplacements, projection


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
    consommations_communes: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, object]:
    """Contenu d'un reseau.yaml décrivant le réseau du classeur.

    Les catalogues (types de postes, niveaux de tension) sont repris de ``modele``.
    Les postes sans position GPS restent présents dans la topologie.
    ``consommations_communes`` (open data EDF, par code INSEE) complète les emplacements.
    """
    positions, fond, lieux, projection = projeter(donnees.postes, parametres)
    # Lisibilité : des postes géographiquement très proches se superposeraient sur la carte.
    positions = ecarter_positions(positions, parametres.ecart_min_postes)
    milieu_x = statistics.median(x for x, _ in positions.values()) if positions else 0.0
    consommateurs = {c.poste_id for c in donnees.consommations}
    par_nom = {poste.nom: poste for poste in donnees.postes}

    def type_poste(nom_poste: str) -> str:
        if nom_poste in sources:
            return type_source
        return type_consommateur if nom_poste in consommateurs else type_autre

    postes = []
    for poste in donnees.postes:
        description: dict[str, object] = {
            "id": poste.nom,
            "nom": poste.nom,
            "type": type_poste(poste.nom),
            "tension_kv": parametres.tension_kv,
        }
        if poste.nom in positions:
            x, y = positions[poste.nom]
            description |= {
                "x": x,
                "y": y,
                "latitude": poste.latitude,
                "longitude": poste.longitude,
                "etiquette": "gauche" if x < milieu_x else "droite",
            }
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
        "fond_carte": fond.model_dump(mode="json") if fond is not None else None,
        "postes": postes,
        "lignes": lignes,
        "transformateurs": [],
        "emplacements": _emplacements(
            lieux, {poste.nom for poste in donnees.postes}, consommations_communes or {}
        ),
        "projection": asdict(projection) if projection is not None else None,
    }


def _cle_nom(nom: str) -> str:
    """Nom comparable : sans accents, casse, espaces, tirets ni apostrophes."""
    sans_accents = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    return "".join(c for c in sans_accents.casefold() if c.isalnum())


def _emplacements(
    lieux: Sequence[tuple[Lieu, Point]],
    noms_postes: Collection[str],
    consommations: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[dict[str, object]]:
    """Emplacements de simulation (identifiant = code INSEE si connu), hors lieux homonymes
    d'un poste existant : il y a déjà un poste dans cette commune."""
    deja_postes = {_cle_nom(nom) for nom in noms_postes}
    emplacements: list[dict[str, object]] = []
    for rang, (lieu, (x, y)) in enumerate(lieux, start=1):
        if _cle_nom(lieu.nom) in deja_postes:
            continue
        emplacement: dict[str, object] = {
            "id": f"C{lieu.code}" if lieu.code else f"E{rang:03d}",
            "nom": lieu.nom,
            "x": x,
            "y": y,
        }
        if lieu.population is not None:
            emplacement["population"] = lieu.population
        emplacement["longitude"], emplacement["latitude"] = lieu.position
        if lieu.code and (conso := (consommations or {}).get(lieu.code)):
            emplacement["consommation_mwh_an"] = conso["mwh"]
            emplacement["annee_consommation"] = conso["annee"]
        emplacements.append(emplacement)
    return emplacements
