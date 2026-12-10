"""Calcul des contraintes actives à partir de l'état des lignes.

Deux mécanismes, tous deux paramétrés dans ``config/contraintes.yaml`` :

* les **règles métier** : « si ces lignes sont dans tel état, alors ces impacts
  apparaissent » (limitations de transit, reports de charge…) ;
* l'**analyse de topologie**, générique : postes hors tension (plus reliés à
  aucune source) et postes en antenne (secours N-1 perdu par rapport à la
  situation où toutes les lignes sont en service).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from backend.app.models.config import (
    Configuration,
    ConfigContraintes,
    Poste,
    Regle,
    RegleTopologique,
)
from backend.app.models.domaine import Contrainte, EtatLigne
from backend.app.services.topologie import Arete, postes_alimentes, postes_securises


def evaluer_contraintes(
    etats_lignes: Sequence[EtatLigne], configuration: Configuration
) -> list[Contrainte]:
    """Contraintes actives, triées de la plus grave à la moins grave."""
    etat_par_ligne = {etat.ligne_id: etat for etat in etats_lignes}
    contraintes = [
        *appliquer_regles(etat_par_ligne, configuration.contraintes),
        *analyser_topologie(etat_par_ligne, configuration),
    ]
    rang = configuration.contraintes.rang
    return sorted(contraintes, key=lambda c: (-rang(c.gravite), c.id))


# =============================================================================
# Règles métier
# =============================================================================


def regle_declenchee(regle: Regle, etat_par_ligne: Mapping[str, EtatLigne]) -> bool:
    """Une règle est déclenchée si toutes ses lignes sont dans l'un des états attendus."""
    return all(
        ligne in etat_par_ligne and etat_par_ligne[ligne].etat in regle.si.etats
        for ligne in regle.si.lignes
    )


def appliquer_regles(
    etat_par_ligne: Mapping[str, EtatLigne], config_contraintes: ConfigContraintes
) -> list[Contrainte]:
    """Contraintes produites par les règles métier déclenchées."""
    contraintes: list[Contrainte] = []
    for regle in config_contraintes.regles:
        if not regle_declenchee(regle, etat_par_ligne):
            continue
        for numero, impact in enumerate(regle.alors, start=1):
            contraintes.append(
                Contrainte(
                    id=f"{regle.id}-{numero}",
                    type=impact.type,
                    gravite=impact.gravite,
                    message=impact.message,
                    origine="regle",
                    regle_id=regle.id,
                    lignes_declenchantes=list(regle.si.lignes),
                    lignes=list(impact.lignes),
                    postes=list(impact.postes),
                    valeur_mw=impact.valeur_mw,
                )
            )
    return contraintes


# =============================================================================
# Analyse de topologie
# =============================================================================


def analyser_topologie(
    etat_par_ligne: Mapping[str, EtatLigne], configuration: Configuration
) -> list[Contrainte]:
    """Postes hors tension et postes en antenne, d'après les lignes en service."""
    reseau = configuration.reseau
    regles = configuration.contraintes.regles_topologiques
    postes = [poste.id for poste in reseau.postes]
    sources = reseau.ids_sources

    toutes_lignes = [Arete(ligne.id, ligne.poste_a, ligne.poste_b) for ligne in reseau.lignes]
    lignes_en_service = [
        arete
        for arete in toutes_lignes
        if arete.id not in etat_par_ligne or etat_par_ligne[arete.id].en_service
    ]

    hors_tension = set(postes) - postes_alimentes(postes, lignes_en_service, sources)
    securises_en_temps_normal = postes_securises(postes, toutes_lignes, sources)
    securises_maintenant = postes_securises(postes, lignes_en_service, sources)
    en_antenne = securises_en_temps_normal - securises_maintenant - hors_tension

    contraintes: list[Contrainte] = []
    for poste in reseau.postes:
        if poste.id in hors_tension and regles.poste_hors_tension.actif:
            contraintes.append(_contrainte_topologique("HT", poste, regles.poste_hors_tension))
        elif poste.id in en_antenne and regles.poste_en_antenne.actif:
            contraintes.append(_contrainte_topologique("ANT", poste, regles.poste_en_antenne))
    return contraintes


def _contrainte_topologique(prefixe: str, poste: Poste, regle: RegleTopologique) -> Contrainte:
    return Contrainte(
        id=f"TOPO-{prefixe}-{poste.id}",
        type=regle.type,
        gravite=regle.gravite,
        message=regle.message.format(id=poste.id, nom=poste.nom),
        origine="topologie",
        postes=[poste.id],
    )
