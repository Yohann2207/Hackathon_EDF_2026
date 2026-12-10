"""Calcul des contraintes actives à partir de l'état des lignes.

Quatre mécanismes, paramétrés dans ``config/contraintes.yaml`` :

* les **règles métier** : « si ces lignes sont dans tel état, alors ces impacts
  apparaissent » (limitations de transit, reports de charge…) ;
* les **règles topologiques**, génériques, issues de l'analyse N-1 : postes hors
  tension et postes en antenne (voir :mod:`analyse_n1`) ;
* les **contraintes textuelles importées** : textes associés à une ligne, affichés
  tant qu'elle est hors service ;
* le **secours insuffisant** : poste hors tension dont la reprise ne couvre pas la
  consommation (voir :mod:`secours`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from backend.app.models.config import (
    ConfigContraintes,
    Configuration,
    ParametresContraintesTextuelles,
    Poste,
    Regle,
    RegleTopologique,
)
from backend.app.models.domaine import BilanSecours, Contrainte, ContrainteTexte, EtatLigne
from backend.app.services.analyse_n1 import AnalyseN1, analyser_n1
from backend.app.services.secours import contraintes_secours

#: Textes de contraintes importés, regroupés par ligne.
TextesParLigne = Mapping[str, Sequence[ContrainteTexte]]


def evaluer_contraintes(
    etats_lignes: Sequence[EtatLigne],
    configuration: Configuration,
    analyse: AnalyseN1 | None = None,
    textes: TextesParLigne | None = None,
    secours: Sequence[BilanSecours] = (),
) -> list[Contrainte]:
    """Contraintes actives, triées de la plus grave à la moins grave.

    Args:
        analyse: analyse N-1 déjà calculée pour ces états (recalculée si absente).
        textes: contraintes textuelles importées, par ligne.
        secours: bilans de secours des postes hors tension.
    """
    etat_par_ligne = {etat.ligne_id: etat for etat in etats_lignes}
    analyse = analyse or analyser_n1(etat_par_ligne, configuration.reseau)
    parametres_textes = configuration.contraintes.contraintes_textuelles
    contraintes = [
        *appliquer_regles(etat_par_ligne, configuration.contraintes),
        *contraintes_topologiques(analyse, etat_par_ligne, configuration),
        *contraintes_textuelles(etat_par_ligne, textes or {}, parametres_textes),
        *contraintes_secours(secours, configuration),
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
# Règles topologiques
# =============================================================================


def contraintes_topologiques(
    analyse: AnalyseN1, etat_par_ligne: Mapping[str, EtatLigne], configuration: Configuration
) -> list[Contrainte]:
    """Postes hors tension (avec leurs lignes hors service) et postes en antenne
    (avec les lignes dont la perte les couperait)."""
    reseau = configuration.reseau
    regles = configuration.contraintes.regles_topologiques
    contraintes: list[Contrainte] = []
    for poste in reseau.postes:
        if poste.id in analyse.hors_tension and regles.poste_hors_tension.actif:
            lignes_coupees = [
                ligne.id
                for ligne in reseau.lignes_du_poste(poste.id)
                if ligne.id in etat_par_ligne and not etat_par_ligne[ligne.id].en_service
            ]
            contraintes.append(
                _contrainte_topologique("HT", poste, regles.poste_hors_tension, lignes_coupees)
            )
        elif poste.id in analyse.en_antenne and regles.poste_en_antenne.actif:
            critiques = analyse.lignes_critiques_du_poste(poste.id)
            contraintes.append(
                _contrainte_topologique("ANT", poste, regles.poste_en_antenne, critiques)
            )
    return contraintes


def contraintes_textuelles(
    etat_par_ligne: Mapping[str, EtatLigne],
    textes: TextesParLigne,
    parametres: ParametresContraintesTextuelles | None,
) -> list[Contrainte]:
    """Textes importés des lignes actuellement hors service."""
    if parametres is None or not parametres.actif:
        return []
    return [
        Contrainte(
            id=f"TXT-{texte.ligne_id}-{texte.numero}",
            type=parametres.type,
            gravite=parametres.gravite,
            message=texte.texte,
            origine="texte",
            lignes_declenchantes=[texte.ligne_id],
            lignes=[texte.ligne_id],
        )
        for ligne_id, liste in textes.items()
        if ligne_id in etat_par_ligne and not etat_par_ligne[ligne_id].en_service
        for texte in liste
    ]


def _contrainte_topologique(
    prefixe: str, poste: Poste, regle: RegleTopologique, lignes: list[str]
) -> Contrainte:
    return Contrainte(
        id=f"TOPO-{prefixe}-{poste.id}",
        type=regle.type,
        gravite=regle.gravite,
        message=regle.message.format(id=poste.id, nom=poste.nom, lignes=", ".join(lignes) or "—"),
        origine="topologie",
        lignes=lignes,
        postes=[poste.id],
    )
