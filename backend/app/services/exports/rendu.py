"""Rendu serveur à partir des tracés et des états utilisés par l'interface."""

from __future__ import annotations

from collections.abc import Mapping
from io import BytesIO

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import PathPatch
from matplotlib.path import Path

from backend.app.models.config import Configuration
from backend.app.models.domaine import EtatReseau, SchemaPoste
from backend.app.services.geometrie import milieu, tracer_lignes

FORMATS_IMAGE = {"svg": "image/svg+xml", "png": "image/png", "pdf": "application/pdf"}
COULEUR_INCONNUE = "#697884"
MARQUEURS = {"cercle": "o", "carre": "s", "losange": "D", "triangle": "^"}


def figure_en_octets(figure: Figure, format_image: str, *, dpi: int = 150) -> bytes:
    sortie = BytesIO()
    with rc_context({"svg.fonttype": "none"}):
        figure.savefig(sortie, format=format_image, dpi=dpi, bbox_inches="tight")
    return sortie.getvalue()


def dessiner_reseau(
    configuration: Configuration,
    etat: EtatReseau,
    *,
    transits: Mapping[str, float] | None = None,
    titre: str = "Réseau HTB",
) -> Figure:
    reseau = configuration.reseau
    fond = reseau.fond_carte
    figure = Figure(
        figsize=(configuration.application.exports.largeur_pouces, 7 if fond else 6),
        facecolor="#edf5fa" if fond else "white",
    )
    axe = figure.subplots()
    axe.set_title(titre)
    if fond:
        for polygone in fond.polygones:
            anneaux = [Path(anneau, closed=True) for anneau in polygone]
            axe.add_patch(
                PathPatch(
                    Path.make_compound_path(*anneaux),
                    facecolor="#f3f5eb",
                    edgecolor="#90a5a9",
                    linewidth=0.6,
                )
            )
        figure.text(0.5, 0.06, fond.attribution, ha="center", fontsize=7)

    etats = {ligne.ligne_id: ligne.etat for ligne in etat.lignes}
    critiques = {risque.ligne_id for risque in etat.risques_n1}
    traces = tracer_lignes(reseau)
    legende: dict[str, Line2D] = {}
    for ligne in reseau.lignes:
        trace = traces[ligne.id]
        if not trace:
            continue
        x, y = zip(*trace, strict=True)
        definition = configuration.etats.etats.get(etats.get(ligne.id, ""))
        couleur = definition.style.couleur if definition else COULEUR_INCONNUE
        libelle = definition.libelle if definition else "État non renseigné"
        if ligne.id in critiques:
            axe.plot(x, y, color="#fbb315", alpha=0.45, linewidth=4)
        (dessin,) = axe.plot(x, y, color=couleur, linewidth=1.3, label=libelle)
        if definition and definition.style.pointilles:
            dessin.set_dashes([float(valeur) / 3 for valeur in definition.style.pointilles.split()])
        elif definition is None:
            dessin.set_linestyle(":")
        legende[libelle] = dessin
        if transits is not None and ligne.id in transits:
            axe.annotate(f"{transits[ligne.id]:g} MW", milieu(trace), fontsize=6)

    couleurs_postes: dict[str, str] = {}
    for contrainte in sorted(
        etat.contraintes, key=lambda c: configuration.contraintes.rang(c.gravite)
    ):
        for poste_id in contrainte.postes:
            couleurs_postes[poste_id] = configuration.contraintes.gravites[
                contrainte.gravite
            ].couleur
    for poste in reseau.postes:
        if poste.x is None or poste.y is None:
            continue
        symbole = reseau.types_postes[poste.type].symbole
        axe.scatter(
            poste.x,
            poste.y,
            marker=MARQUEURS[symbole],
            s=21,
            edgecolors="#273847",
            facecolors=couleurs_postes.get(poste.id, "white"),
            zorder=4,
        )
        gauche = poste.etiquette == "gauche"
        axe.annotate(
            poste.nom,
            (poste.x, poste.y),
            xytext=(-4 if gauche else 4, 3),
            textcoords="offset points",
            ha="right" if gauche else "left",
            fontsize=7,
        )
    if legende:
        if critiques:
            legende["Risque N-1"] = Line2D([], [], color="#fbb315", linewidth=3)
        axe.legend(handles=list(legende.values()), loc="upper left", fontsize=7)
    axe.autoscale_view()
    axe.set_aspect("equal")
    axe.invert_yaxis()
    axe.axis("off")
    return figure


def dessiner_schema_poste(configuration: Configuration, schema: SchemaPoste) -> Figure:
    figure = Figure(figsize=(7, 3.2))
    axe = figure.subplots()
    for barre in schema.barres:
        axe.plot([barre.x_debut, barre.x_fin], [barre.y, barre.y], color="#273847")
        axe.text(barre.x_debut, barre.y + 13, f"{barre.tension_kv} kV", fontsize=8)
    for depart in schema.departs:
        definition = configuration.etats.etats.get(depart.etat)
        couleur = definition.style.couleur if definition else COULEUR_INCONNUE
        axe.plot([depart.x] * 2, [depart.y_barre, depart.y_extremite], color=couleur)
        axe.scatter(
            depart.x,
            (depart.y_barre + depart.y_extremite) / 2,
            marker="s",
            edgecolors=couleur,
            facecolors=couleur if depart.en_service else "white",
        )
        axe.text(depart.x, depart.y_extremite - 8, depart.vers_poste_nom, ha="center", fontsize=8)
    for transformateur in schema.transformateurs:
        x, y1, y2 = transformateur.x, transformateur.y_primaire, transformateur.y_secondaire
        axe.plot([x, x], [y1, y2], color="#273847")
        axe.text(x + 6, (y1 + y2) / 2, transformateur.nom, fontsize=8)
    axe.set(xlim=(0, schema.largeur), ylim=(schema.hauteur, 0))
    axe.axis("off")
    return figure
