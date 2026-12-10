"""Rapport Word d'une journée, établi à partir de la base et de la configuration."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, time, timedelta
from io import BytesIO

from docx import Document
from docx.document import Document as DocumentType
from docx.shared import Inches, Pt, RGBColor

from backend.app.models.config import Configuration
from backend.app.services.chronologie import evenements_entre, fenetres_contraintes
from backend.app.services.etat import etat_reseau_a
from backend.app.services.exports.rendu import (
    dessiner_reseau,
    dessiner_schema_poste,
    figure_en_octets,
)
from backend.app.services.schema_poste import construire_schema_poste

TYPE_MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_POSTES = 8


def creer_document() -> DocumentType:
    """Document Word vide, avec la mise en forme commune à tous les rapports."""
    doc = Document()
    for nom, taille in (("Normal", 12), ("Title", 18), ("Heading 1", 15), ("Heading 2", 13)):
        police = doc.styles[nom].font
        police.name = "Times New Roman"
        police.size = Pt(taille)
        police.color.rgb = RGBColor.from_string("000000")
    doc.styles["Normal"].paragraph_format.line_spacing = 1.1
    doc.styles["Normal"].paragraph_format.space_after = Pt(6)
    section = doc.sections[0]
    section.left_margin = section.right_margin = Inches(1)
    return doc


def generer_rapport(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    jour: date,
    heure: time,
    maintenant: datetime,
) -> bytes:
    debut = datetime.combine(jour, time.min)
    fin = debut + timedelta(days=1)
    instant = datetime.combine(jour, heure)
    etat = etat_reseau_a(connexion, configuration, instant, maintenant)
    evenements = evenements_entre(connexion, configuration, debut, fin, maintenant)
    fenetres = fenetres_contraintes(connexion, configuration, debut, fin, maintenant)
    reseau = configuration.reseau
    postes = reseau.postes_par_id
    lignes = reseau.lignes_par_id
    dpi = configuration.application.exports.dpi_png
    doc = creer_document()
    doc.add_heading(f"Rapport d'exploitation du {jour:%d/%m/%Y}", level=0)
    doc.add_paragraph(f"{reseau.nom} · Situation à {instant:%H:%M}")
    if etat.temporalite is None:
        doc.add_paragraph("Le classeur ne couvre pas cet instant.")
    carte = dessiner_reseau(configuration, etat)
    doc.add_picture(BytesIO(figure_en_octets(carte, "png", dpi=dpi)), width=Inches(5.4))

    doc.add_heading("Travaux et indisponibilités", level=1)
    if not evenements:
        doc.add_paragraph("Aucun événement enregistré pour cette journée.")
    for evenement in evenements:
        debut_visible = max(evenement.debut, debut)
        fin_visible = min(evenement.fin or fin, fin)
        libelle = configuration.etats.etats[evenement.etat].libelle
        ligne = lignes[evenement.ligne_id].nom
        annotation = f" — {evenement.annotation}" if evenement.annotation else ""
        fin_libelle = "24 h 00" if fin_visible == fin else f"{fin_visible:%H h %M}"
        doc.add_paragraph(
            f"{debut_visible:%H h %M} à {fin_libelle} · {ligne} · {libelle}{annotation}"
        )

    doc.add_heading("Contraintes de la journée", level=1)
    if not fenetres:
        doc.add_paragraph("Aucune contrainte enregistrée pour cette journée.")
    for fenetre in fenetres:
        fin_libelle = "24 h 00" if fenetre.fin == fin else f"{fenetre.fin:%H h %M}"
        doc.add_paragraph(f"{fenetre.debut:%H h %M} à {fin_libelle} · {fenetre.contrainte.message}")

    doc.add_heading(f"Risques N-1 à {instant:%H:%M}", level=1)
    if not etat.analyse_n1_disponible:
        doc.add_paragraph("L’analyse N-1 est indisponible pour cette situation.")
    elif not etat.risques_n1:
        doc.add_paragraph("Aucun risque N-1 identifié à cet instant.")
    for risque in etat.risques_n1:
        impacts = ", ".join(postes[poste_id].nom for poste_id in risque.postes_coupes)
        doc.add_paragraph(f"La perte de {lignes[risque.ligne_id].nom} couperait {impacts}.")

    concerns = dict.fromkeys(
        poste_id for fenetre in fenetres for poste_id in fenetre.contrainte.postes
    )
    if concerns and etat.temporalite is not None:
        doc.add_heading(f"Sous-schémas des postes à {instant:%H:%M}", level=1)
        for poste_id in list(concerns)[:MAX_POSTES]:
            doc.add_heading(postes[poste_id].nom, level=2)
            schema = construire_schema_poste(poste_id, configuration, etat)
            figure = dessiner_schema_poste(configuration, schema)
            doc.add_picture(BytesIO(figure_en_octets(figure, "png", dpi=dpi)), width=Inches(6))
        if len(concerns) > MAX_POSTES:
            doc.add_paragraph(f"Le rapport présente les {MAX_POSTES} premiers postes concernés.")

    sortie = BytesIO()
    doc.save(sortie)
    return sortie.getvalue()
