"""Réalimentation automatique d'un poste privé d'alimentation.

Pour un poste hors tension à un instant (situation réelle, éventuellement modifiée par un
scénario de simulation), le service :

1. cherche les chemins qui le relient à un poste alimenté en fermant le moins de lignes
   possible (:mod:`chemins_realimentation`) ;
2. évalue chaque chemin en rejouant la situation **après** les manœuvres : postes
   réalimentés, contraintes à respecter (avec celles que les manœuvres font apparaître),
   puissance à reprendre ;
3. estime la charge de chaque ligne du chemin et la compare à sa capacité.

Limite assumée : pas de calcul de répartition des flux. La charge d'une ligne est
estimée par le transit mesuré à l'instant (s'il existe) augmenté de toute la puissance
reprise : c'est un majorant prudent pour un chemin en série. Sans capacité renseignée
(``capacite_mw`` dans reseau.yaml), la surcharge reste « inconnue ». Rien n'est enregistré.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime, timedelta

from backend.app.db import depot
from backend.app.models.config import Configuration, Ligne
from backend.app.models.domaine import (
    ContrainteChemin,
    EtapeChemin,
    EtatLigne,
    EtatReseau,
    LigneAjoutee,
    PosteAjoute,
    PropositionRealimentation,
    Realimentation,
)
from backend.app.services.analyse_n1 import analyser_n1, ordonner_postes
from backend.app.services.chemins_realimentation import Chemin, Liaison, chemins_alternatifs
from backend.app.services.contraintes import TextesParLigne
from backend.app.services.etat import composer_etat_reseau, etats_lus_en_base, source_observee
from backend.app.services.secours import ContexteSecours, contexte_secours
from backend.app.services.simulation import (
    ANNOTATION_AJOUT,
    ErreurSimulation,
    _etat_simule,
    appliquer_scenario,
    etendre_reseau,
)
from backend.app.services.topologie import Arete, postes_alimentes


def capacite_de(ligne: Ligne, configuration: Configuration) -> float | None:
    """Capacité de la ligne, à défaut celle de son niveau de tension."""
    if ligne.capacite_mw is not None:
        return ligne.capacite_mw
    return configuration.reseau.niveaux_tension[ligne.tension_kv].capacite_mw


def _liaisons(etats: Sequence[EtatLigne], configuration: Configuration) -> list[Liaison]:
    """Lignes du réseau avec leur état de service (une ligne sans état est en service)."""
    en_service = {etat.ligne_id: etat.en_service for etat in etats}
    defaut = configuration.application.realimentation.longueur_defaut_km
    return [
        Liaison(
            id=ligne.id,
            a=ligne.poste_a,
            b=ligne.poste_b,
            en_service=en_service.get(ligne.id, True),
            longueur_km=ligne.longueur_km or defaut,
        )
        for ligne in configuration.reseau.lignes
    ]


def _postes_alimentes(liaisons: Sequence[Liaison], configuration: Configuration) -> set[str]:
    reseau = configuration.reseau
    aretes = [Arete(liaison.id, liaison.a, liaison.b) for liaison in liaisons if liaison.en_service]
    return postes_alimentes([poste.id for poste in reseau.postes], aretes, reseau.ids_sources)


def proposer_realimentation(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    instant: datetime,
    maintenant: datetime,
    poste_id: str,
    *,
    hors_service: Collection[str] = (),
    en_service: Collection[str] = (),
    lignes_sinistrees: Collection[str] = (),
    postes_ajoutes: Sequence[PosteAjoute] = (),
    lignes_ajoutees: Sequence[LigneAjoutee] = (),
) -> Realimentation:
    """Chemins pour réalimenter ``poste_id`` à l'instant, après application du scénario.

    Raises:
        ErreurSimulation: poste ou ligne inconnus, scénario incohérent, instant non couvert
            ou sources d'énergie non renseignées.
    """
    # Les ouvrages ajoutés par la simulation font partie du réseau étudié.
    reseau = etendre_reseau(configuration.reseau, postes_ajoutes, lignes_ajoutees)
    configuration = configuration.model_copy(update={"reseau": reseau})
    if poste_id not in reseau.postes_par_id:
        raise ErreurSimulation(f"Poste inconnu : {poste_id}.")
    if not reseau.ids_sources:
        raise ErreurSimulation("Aucune source d'énergie renseignée : recherche impossible.")
    if source_observee(instant, maintenant, configuration) is None:
        raise ErreurSimulation("Aucune donnée d'état à cet instant.")

    reels = etats_lus_en_base(connexion, configuration, instant, maintenant)
    ajoutees = [
        _etat_simule(
            ligne.id, configuration.etats.etat_par_defaut, configuration.etats, ANNOTATION_AJOUT
        )
        for ligne in lignes_ajoutees
    ]
    etats = appliquer_scenario(
        [*reels, *ajoutees],
        configuration,
        hors_service=[*hors_service, *lignes_sinistrees],
        en_service=en_service,
    )
    simulation = bool(
        hors_service or en_service or lignes_sinistrees or postes_ajoutes or lignes_ajoutees
    )
    liaisons = _liaisons(etats, configuration)
    alimentes = _postes_alimentes(liaisons, configuration)
    if poste_id in alimentes:
        return Realimentation(
            instant=instant, poste_id=poste_id, simulation=simulation, statut="deja_alimente"
        )

    chemins = chemins_alternatifs(
        poste_id,
        alimentes,
        liaisons,
        configuration.application.realimentation.propositions_max,
        interdites=lignes_sinistrees,  # un ouvrage détruit ne se referme pas
    )
    if not chemins:
        return Realimentation(
            instant=instant, poste_id=poste_id, simulation=simulation, statut="aucun_chemin"
        )

    secours = contexte_secours(connexion, configuration, instant)
    textes = depot.lire_contraintes_texte(connexion)
    avant = composer_etat_reseau(
        instant, maintenant, etats, configuration, textes=textes, secours=secours
    )
    validite = timedelta(minutes=configuration.application.transits.validite_minutes)
    transits = {
        t.ligne_id: abs(t.valeur_mw) for t in depot.lire_transits_a(connexion, instant, validite)
    }
    contexte = _Contexte(
        configuration, instant, maintenant, etats, avant, secours, textes, transits, simulation
    )
    propositions = [
        _evaluer(rang, chemin, liaisons, contexte) for rang, chemin in enumerate(chemins, start=1)
    ]
    return Realimentation(
        instant=instant,
        poste_id=poste_id,
        simulation=simulation,
        statut="chemin_trouve",
        propositions=propositions,
    )


class _Contexte:
    """Données communes à l'évaluation de toutes les propositions."""

    def __init__(
        self,
        configuration: Configuration,
        instant: datetime,
        maintenant: datetime,
        etats: Sequence[EtatLigne],
        avant: EtatReseau,
        secours: ContexteSecours | None,
        textes: TextesParLigne,
        transits: Mapping[str, float],
        simulation: bool,
    ) -> None:
        self.configuration = configuration
        self.instant = instant
        self.maintenant = maintenant
        self.etats = etats
        self.avant = avant
        self.secours = secours
        self.textes = textes
        self.transits = transits
        self.simulation = simulation


def _evaluer(
    rang: int, chemin: Chemin, liaisons: Sequence[Liaison], contexte: _Contexte
) -> PropositionRealimentation:
    """Rejoue la situation après les manœuvres du chemin et en tire le bilan."""
    configuration = contexte.configuration
    reseau = configuration.reseau
    par_id = {liaison.id: liaison for liaison in liaisons}
    a_fermer = [ligne for ligne in chemin.lignes if not par_id[ligne].en_service]

    apres_etats = appliquer_scenario(contexte.etats, configuration, en_service=a_fermer)
    apres = composer_etat_reseau(
        contexte.instant,
        contexte.maintenant,
        apres_etats,
        configuration,
        textes=contexte.textes,
        secours=contexte.secours,
        simulation=True,
    )
    hors_tension_avant = analyser_n1({e.ligne_id: e for e in contexte.etats}, reseau).hors_tension
    hors_tension_apres = analyser_n1({e.ligne_id: e for e in apres_etats}, reseau).hors_tension
    realimentes = ordonner_postes(hors_tension_avant - hors_tension_apres, reseau)
    restants = ordonner_postes(hors_tension_apres, reseau)

    charge = _charge_reprise(realimentes, contexte.secours)
    etapes = _etapes(chemin, par_id, charge, contexte)
    return PropositionRealimentation(
        rang=rang,
        postes=list(chemin.postes),
        source_id=chemin.postes[0],
        etapes=etapes,
        lignes_a_fermer=a_fermer,
        manoeuvres=len(a_fermer),
        longueur_km=chemin.cout[1],
        postes_realimentes=realimentes,
        postes_restant_hors_tension=restants,
        charge_reprise_mw=charge,
        contraintes=_contraintes_a_respecter(contexte.avant, apres, chemin, realimentes),
        surcharges=[etape.ligne_id for etape in etapes if etape.surcharge == "surcharge"],
    )


def _charge_reprise(postes: Sequence[str], secours: ContexteSecours | None) -> float | None:
    """Somme des consommations connues des postes réalimentés (None si aucune n'est connue)."""
    if secours is None:
        return None
    valeurs = [secours.consommations[p] for p in postes if p in secours.consommations]
    return round(sum(valeurs), 2) if valeurs else None


def _etapes(
    chemin: Chemin, par_id: Mapping[str, Liaison], charge: float | None, contexte: _Contexte
) -> list[EtapeChemin]:
    """Détail des lignes du chemin, de la source vers le poste visé, avec leur charge."""
    configuration = contexte.configuration
    etat_par_ligne = {etat.ligne_id: etat for etat in contexte.etats}
    etapes: list[EtapeChemin] = []
    for index, ligne_id in enumerate(chemin.lignes):
        ligne = configuration.reseau.lignes_par_id[ligne_id]
        transit = contexte.transits.get(ligne_id)
        connue = [valeur for valeur in (transit, charge) if valeur is not None]
        estimee = round(sum(connue), 2) if connue else None
        capacite = capacite_de(ligne, configuration)
        if capacite is None or estimee is None:
            surcharge = "inconnue"
        else:
            surcharge = "surcharge" if estimee > capacite else "ok"
        etapes.append(
            EtapeChemin(
                ligne_id=ligne_id,
                depuis=chemin.postes[index],
                vers=chemin.postes[index + 1],
                a_fermer=not par_id[ligne_id].en_service,
                etat_actuel=etat_par_ligne[ligne_id].etat,
                longueur_km=ligne.longueur_km,
                transit_mw=transit,
                charge_estimee_mw=estimee,
                capacite_mw=capacite,
                surcharge=surcharge,
            )
        )
    return etapes


def _contraintes_a_respecter(
    avant: EtatReseau, apres: EtatReseau, chemin: Chemin, realimentes: Sequence[str]
) -> list[ContrainteChemin]:
    """Contraintes de la situation finale qui concernent le chemin, ou qu'il fait apparaître."""
    anciennes = {contrainte.id for contrainte in avant.contraintes}
    postes = set(chemin.postes) | set(realimentes)
    lignes = set(chemin.lignes)
    retenues = []
    for contrainte in apres.contraintes:
        nouvelle = contrainte.id not in anciennes
        concerne = bool(postes & set(contrainte.postes) or lignes & set(contrainte.lignes))
        if nouvelle or concerne:
            retenues.append(ContrainteChemin(contrainte=contrainte, nouvelle=nouvelle))
    return retenues
