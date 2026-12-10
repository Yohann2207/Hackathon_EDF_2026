"""Sous-schéma unifilaire simplifié d'un poste : jeux de barres, départs et transformateurs.

La disposition est calculée ici, une seule fois : le front (SVG) et les exports
(matplotlib) dessinent les éléments aux coordonnées fournies, sans logique de mise en page.

Disposition (repère SVG, y vers le bas) :

* un jeu de barres horizontal par niveau de tension, du plus élevé (en haut) au plus bas ;
* les transformateurs à gauche, en traits verticaux entre leurs deux jeux de barres ;
* les départs de lignes à droite, en traits verticaux montant depuis leur jeu de barres.
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.app.models.config import Configuration, ConfigReseau
from backend.app.models.domaine import (
    BarreSchema,
    Contrainte,
    DepartSchema,
    EtatReseau,
    SchemaPoste,
    TransformateurSchema,
)

# Dimensions du dessin, en unités SVG.
MARGE = 40.0
PAS_HORIZONTAL = 110.0  # distance entre deux départs ou transformateurs
ECART_BARRES = 190.0  # distance verticale entre deux jeux de barres
HAUTEUR_DEPART = 90.0  # longueur d'un départ de ligne au-dessus de sa barre
ESPACE_ETIQUETTE = 50.0  # place réservée au nom des départs du jeu de barres du haut


class PosteInconnu(KeyError):
    """Aucun poste ne porte cet identifiant."""


def contraintes_du_poste(
    poste_id: str, contraintes: Sequence[Contrainte], reseau: ConfigReseau
) -> list[Contrainte]:
    """Contraintes qui citent le poste, ou l'une des lignes qui y sont raccordées."""
    lignes = {ligne.id for ligne in reseau.lignes_du_poste(poste_id)}
    return [c for c in contraintes if poste_id in c.postes or lignes.intersection(c.lignes)]


def construire_schema_poste(
    poste_id: str, configuration: Configuration, etat: EtatReseau
) -> SchemaPoste:
    """Sous-schéma d'un poste dans la situation ``etat``.

    Raises:
        PosteInconnu: l'identifiant ne correspond à aucun poste de reseau.yaml.
    """
    reseau = configuration.reseau
    poste = reseau.postes_par_id.get(poste_id)
    if poste is None:
        raise PosteInconnu(poste_id)

    lignes = reseau.lignes_du_poste(poste_id)
    transformateurs = reseau.transformateurs_du_poste(poste_id)
    tensions = sorted(
        {ligne.tension_kv for ligne in lignes}
        | {kv for t in transformateurs for kv in (t.primaire_kv, t.secondaire_kv)}
        or {poste.tension_kv},
        reverse=True,
    )
    y_barre = {
        kv: MARGE + ESPACE_ETIQUETTE + HAUTEUR_DEPART + rang * ECART_BARRES
        for rang, kv in enumerate(tensions)
    }

    # Colonnes : d'abord les transformateurs, puis les départs (numérotés par jeu de barres).
    nb_departs_max = max(
        (sum(1 for ligne in lignes if ligne.tension_kv == kv) for kv in tensions), default=0
    )
    nb_colonnes = max(len(transformateurs) + nb_departs_max, 1)
    largeur = 2 * MARGE + nb_colonnes * PAS_HORIZONTAL

    def x_colonne(colonne: int) -> float:
        return MARGE + (colonne + 0.5) * PAS_HORIZONTAL

    schemas_transformateurs = [
        TransformateurSchema(
            id=t.id,
            nom=t.nom,
            puissance_mva=t.puissance_mva,
            primaire_kv=t.primaire_kv,
            secondaire_kv=t.secondaire_kv,
            x=x_colonne(colonne),
            y_primaire=y_barre[t.primaire_kv],
            y_secondaire=y_barre[t.secondaire_kv],
        )
        for colonne, t in enumerate(transformateurs)
    ]

    etats = {e.ligne_id: e for e in etat.lignes}
    departs: list[DepartSchema] = []
    for kv in tensions:
        lignes_de_la_barre = [ligne for ligne in lignes if ligne.tension_kv == kv]
        for rang, ligne in enumerate(lignes_de_la_barre):
            autre_id = ligne.poste_b if ligne.poste_a == poste_id else ligne.poste_a
            etat_ligne = etats.get(ligne.id)
            etat_nom = etat_ligne.etat if etat_ligne else configuration.etats.etat_par_defaut
            departs.append(
                DepartSchema(
                    ligne_id=ligne.id,
                    nom=ligne.nom,
                    vers_poste_id=autre_id,
                    vers_poste_nom=reseau.postes_par_id[autre_id].nom,
                    tension_kv=kv,
                    etat=etat_nom,
                    en_service=configuration.etats.est_en_service(etat_nom),
                    x=x_colonne(len(transformateurs) + rang),
                    y_barre=y_barre[kv],
                    y_extremite=y_barre[kv] - HAUTEUR_DEPART,
                )
            )

    barres = [
        BarreSchema(tension_kv=kv, y=y_barre[kv], x_debut=MARGE, x_fin=largeur - MARGE)
        for kv in tensions
    ]
    return SchemaPoste(
        poste=poste,
        type_libelle=reseau.types_postes[poste.type].libelle,
        instant=etat.instant,
        largeur=largeur,
        hauteur=y_barre[tensions[-1]] + MARGE + ESPACE_ETIQUETTE,
        barres=barres,
        departs=departs,
        transformateurs=schemas_transformateurs,
        contraintes=contraintes_du_poste(poste_id, etat.contraintes, reseau),
    )
