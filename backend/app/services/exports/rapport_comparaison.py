"""Rapport Word de la comparaison de deux situations du réseau.

Résume ce que montre le mode « comparaison » de l'interface : la synthèse des écarts,
les deux schémas, les lignes dont l'état change, les contraintes et les risques N-1 qui
apparaissent ou disparaissent entre les deux instants.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from io import BytesIO

from docx.document import Document as DocumentType
from docx.shared import Inches

from backend.app.models.config import Configuration
from backend.app.models.domaine import Contrainte, EtatReseau
from backend.app.services.diff import comparer
from backend.app.services.etat import etat_reseau_a
from backend.app.services.exports.rapport_docx import TYPE_MIME_DOCX, creer_document
from backend.app.services.exports.rendu import dessiner_reseau, figure_en_octets

__all__ = ["TYPE_MIME_DOCX", "generer_rapport_comparaison"]

LIBELLES_SOURCE = {"historique": "historique", "previsionnel": "prévisionnel"}


def _date(instant: datetime) -> str:
    return f"{instant:%d/%m/%Y à %H:%M}"


def _situation(etat: EtatReseau) -> str:
    source = LIBELLES_SOURCE.get(etat.temporalite or "", "sans donnée")
    return f"{_date(etat.instant)} ({source})"


def _libelle_contrainte(contrainte: Contrainte, configuration: Configuration) -> str:
    gravite = configuration.contraintes.gravites.get(contrainte.gravite)
    niveau = gravite.libelle if gravite else contrainte.gravite
    return f"[{niveau}] {contrainte.message}"


def _liste(doc: DocumentType, elements: list[str], vide: str) -> None:
    if not elements:
        doc.add_paragraph(vide)
    for element in elements:
        doc.add_paragraph(element, style="List Bullet")


def generer_rapport_comparaison(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    t1: datetime,
    t2: datetime,
    maintenant: datetime,
) -> bytes:
    """Document Word résumant la comparaison de la situation à ``t1`` avec celle à ``t2``."""
    avant = etat_reseau_a(connexion, configuration, t1, maintenant)
    apres = etat_reseau_a(connexion, configuration, t2, maintenant)
    ecarts = comparer(avant, apres)
    reseau = configuration.reseau
    lignes = reseau.lignes_par_id
    postes = reseau.postes_par_id
    etats = configuration.etats.etats

    doc = creer_document()
    doc.add_heading("Comparaison de deux situations du réseau", level=0)
    doc.add_paragraph(reseau.nom)
    doc.add_paragraph(f"Situation A : {_situation(avant)}")
    doc.add_paragraph(f"Situation B : {_situation(apres)}")

    if not ecarts.donnees_disponibles:
        doc.add_paragraph(
            "La comparaison exige deux dates couvertes par les données : "
            "au moins l'une des deux situations est inconnue."
        )
        return _octets(doc)

    risques_avant = {r.ligne_id: r for r in avant.risques_n1}
    risques_apres = {r.ligne_id: r for r in apres.risques_n1}
    nouveaux_risques = [r for ligne, r in risques_apres.items() if ligne not in risques_avant]
    risques_resolus = [r for ligne, r in risques_avant.items() if ligne not in risques_apres]

    doc.add_heading("Synthèse", level=1)
    _liste(
        doc,
        [
            f"{len(ecarts.changements)} ligne(s) changent d'état ou d'annotation.",
            f"{len(ecarts.contraintes_apparues)} contrainte(s) apparaissent, "
            f"{len(ecarts.contraintes_disparues)} disparaissent, "
            f"{ecarts.nb_contraintes_maintenues} sont présentes aux deux instants.",
            f"Risques N-1 : {len(avant.risques_n1)} en A, {len(apres.risques_n1)} en B "
            f"({len(nouveaux_risques)} nouveau(x), {len(risques_resolus)} levé(s)).",
        ],
        "",
    )

    dpi = configuration.application.exports.dpi_png
    for nom, etat in (("A", avant), ("B", apres)):
        doc.add_heading(f"Schéma de la situation {nom} : {_date(etat.instant)}", level=1)
        figure = dessiner_reseau(configuration, etat, titre=f"Réseau le {_date(etat.instant)}")
        doc.add_picture(BytesIO(figure_en_octets(figure, "png", dpi=dpi)), width=Inches(5.4))

    doc.add_heading(f"Lignes modifiées ({len(ecarts.changements)})", level=1)
    if not ecarts.changements:
        doc.add_paragraph("Aucune ligne ne change d'état.")
    else:
        tableau = doc.add_table(rows=1, cols=4)
        tableau.style = "Table Grid"
        en_tete = ("Ligne", "Situation A", "Situation B", "Annotation en B")
        for position, titre in enumerate(en_tete):
            tableau.rows[0].cells[position].text = titre
        for changement in ecarts.changements:
            cellules = tableau.add_row().cells
            cellules[0].text = lignes[changement.ligne_id].nom
            cellules[1].text = etats[changement.avant.etat].libelle
            cellules[2].text = etats[changement.apres.etat].libelle
            cellules[3].text = changement.apres.annotation or ""

    doc.add_heading(f"Contraintes apparues ({len(ecarts.contraintes_apparues)})", level=1)
    _liste(
        doc,
        [_libelle_contrainte(c, configuration) for c in ecarts.contraintes_apparues],
        "Aucune contrainte n'apparaît.",
    )
    doc.add_heading(f"Contraintes disparues ({len(ecarts.contraintes_disparues)})", level=1)
    _liste(
        doc,
        [_libelle_contrainte(c, configuration) for c in ecarts.contraintes_disparues],
        "Aucune contrainte ne disparaît.",
    )

    doc.add_heading("Risques N-1", level=1)
    if not (avant.analyse_n1_disponible and apres.analyse_n1_disponible):
        doc.add_paragraph("L'analyse N-1 est indisponible : sources d'énergie non renseignées.")
    else:
        for titre, risques, vide in (
            ("Nouveaux risques en B", nouveaux_risques, "Aucun nouveau risque."),
            ("Risques levés en B", risques_resolus, "Aucun risque levé."),
        ):
            doc.add_heading(titre, level=2)
            _liste(
                doc,
                [
                    f"La perte de {lignes[r.ligne_id].nom} couperait "
                    + ", ".join(postes[p].nom for p in r.postes_coupes)
                    + "."
                    for r in risques
                ],
                vide,
            )
    return _octets(doc)


def _octets(doc: DocumentType) -> bytes:
    sortie = BytesIO()
    doc.save(sortie)
    return sortie.getvalue()
