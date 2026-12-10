"""Simulation interactive : « et si on coupait, ou construisait, ces ouvrages ? »

La simulation part de la situation réelle (historique ou prévisionnelle) à un
instant, puis y applique un scénario :

* mises hors service ou remises en service virtuelles de lignes ;
* postes ajoutés sur des emplacements fixes (``emplacements`` de reseau.yaml) ;
* lignes ajoutées entre deux postes, existants ou ajoutés.

Contraintes et risques N-1 sont ensuite recalculés sur le réseau ainsi modifié.
Rien n'est enregistré en base. Avant tout calcul, les règles de
``contraintes.yaml › simulation`` sont vérifiées : par défaut, un scénario qui
isolerait une source du reste du réseau est refusé (créer d'abord un autre
chemin, puis couper, reste possible).

Pour simuler la perte d'un second ouvrage après une consignation, il suffit de
citer les deux lignes dans ``hors_service``.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import datetime

from pydantic import ValidationError

from backend.app.db import depot
from backend.app.models.config import ConfigEtats, ConfigReseau, Configuration, Ligne, Poste
from backend.app.models.domaine import EtatLigne, EtatReseau, LigneAjoutee, PosteAjoute, Source
from backend.app.services.estimation_cout import ErreurEstimation, estimer_lignes
from backend.app.services.etat import composer_etat_reseau, etats_lus_en_base, source_observee
from backend.app.services.relief import FournisseurRelief
from backend.app.services.secours import ContexteSecours, contexte_secours
from backend.app.services.topologie import Arete, sources_isolees

ANNOTATION_HORS_SERVICE = "Mise hors service simulée"
ANNOTATION_EN_SERVICE = "Remise en service simulée"
ANNOTATION_AJOUT = "Ligne ajoutée (simulation)"


class ErreurSimulation(ValueError):
    """Scénario incohérent ou contraire aux règles d'exploitation (réponse HTTP 422)."""


# --- Réseau modifié --------------------------------------------------------------------------


def etendre_reseau(
    reseau: ConfigReseau,
    postes_ajoutes: Sequence[PosteAjoute] = (),
    lignes_ajoutees: Sequence[LigneAjoutee] = (),
) -> ConfigReseau:
    """Copie du réseau complétée par les postes et lignes ajoutés (fonction pure).

    La copie est revalidée comme reseau.yaml : identifiants uniques, extrémités connues,
    tensions déclarées.

    Raises:
        ErreurSimulation: emplacement inconnu ou déjà occupé, ouvrage incohérent.
    """
    if not postes_ajoutes and not lignes_ajoutees:
        return reseau
    nouveaux_postes = _postes_sur_emplacements(reseau, postes_ajoutes)
    noms = {p.id: p.nom for p in [*reseau.postes, *nouveaux_postes]}
    nouvelles_lignes = [
        Ligne(
            id=ligne.id,
            nom=f"{noms.get(ligne.poste_a, ligne.poste_a)} - "
            f"{noms.get(ligne.poste_b, ligne.poste_b)}",
            poste_a=ligne.poste_a,
            poste_b=ligne.poste_b,
            tension_kv=ligne.tension_kv or _tension_par_defaut(reseau),
        )
        for ligne in lignes_ajoutees
    ]
    donnees = reseau.model_dump()
    donnees["postes"] += [p.model_dump() for p in nouveaux_postes]
    donnees["lignes"] += [ligne.model_dump() for ligne in nouvelles_lignes]
    try:
        return ConfigReseau.model_validate(donnees)
    except ValidationError as erreur:
        messages = [str(detail["msg"]).removeprefix("Value error, ") for detail in erreur.errors()]
        raise ErreurSimulation("Scénario incohérent : " + " ; ".join(messages)) from erreur


def _postes_sur_emplacements(
    reseau: ConfigReseau, postes_ajoutes: Sequence[PosteAjoute]
) -> list[Poste]:
    occupes: set[str] = set()
    postes: list[Poste] = []
    for ajout in postes_ajoutes:
        emplacement = reseau.emplacements_par_id.get(ajout.emplacement_id)
        if emplacement is None:
            raise ErreurSimulation(f"Emplacement inconnu : {ajout.emplacement_id}.")
        if emplacement.id in occupes:
            raise ErreurSimulation(f"Emplacement déjà occupé : {emplacement.nom}.")
        occupes.add(emplacement.id)
        postes.append(
            Poste(
                id=ajout.id,
                nom=ajout.nom or emplacement.nom,
                type=ajout.type or _type_par_defaut(reseau),
                tension_kv=ajout.tension_kv or _tension_par_defaut(reseau),
                x=emplacement.x,
                y=emplacement.y,
                latitude=emplacement.latitude,
                longitude=emplacement.longitude,
                reprise_mw=dict(ajout.reprise_mw),
            )
        )
    return postes


def _type_par_defaut(reseau: ConfigReseau) -> str:
    """Premier type de poste qui n'est pas une source (sinon le premier type déclaré)."""
    types = reseau.types_postes
    return next((nom for nom, t in types.items() if not t.est_source), next(iter(types)))


def _tension_par_defaut(reseau: ConfigReseau) -> int:
    """Plus petit niveau de tension déclaré."""
    return min(reseau.niveaux_tension)


# --- États des lignes ------------------------------------------------------------------------


def appliquer_scenario(
    etats_lignes: Sequence[EtatLigne],
    configuration: Configuration,
    *,
    hors_service: Collection[str] = (),
    en_service: Collection[str] = (),
) -> list[EtatLigne]:
    """Remplace l'état des lignes citées par un état simulé (fonction pure)."""
    hors_service, en_service = set(hors_service), set(en_service)
    if inconnues := (hors_service | en_service) - configuration.reseau.lignes_par_id.keys():
        raise ErreurSimulation(f"Lignes inconnues : {', '.join(sorted(inconnues))}.")
    if contradictoires := hors_service & en_service:
        raise ErreurSimulation(
            f"Lignes à la fois hors service et en service : {', '.join(sorted(contradictoires))}."
        )

    etats = configuration.etats
    resultat: list[EtatLigne] = []
    for etat in etats_lignes:
        if etat.ligne_id in hors_service:
            etat = _etat_simule(etat.ligne_id, etats.etat_hors_service_simule, etats)
        elif etat.ligne_id in en_service:
            etat = _etat_simule(etat.ligne_id, etats.etat_par_defaut, etats)
        resultat.append(etat)
    return resultat


def _etat_simule(
    ligne_id: str, etat: str, etats: ConfigEtats, annotation: str | None = None
) -> EtatLigne:
    en_service = etats.est_en_service(etat)
    return EtatLigne(
        ligne_id=ligne_id,
        etat=etat,
        en_service=en_service,
        source=Source.SIMULATION,
        annotation=annotation or (ANNOTATION_EN_SERVICE if en_service else ANNOTATION_HORS_SERVICE),
    )


# --- Règles d'exploitation -------------------------------------------------------------------


def sources_isolees_dans(reseau: ConfigReseau, etats_lignes: Sequence[EtatLigne]) -> set[str]:
    """Sources reliées à aucun autre poste, d'après l'état des lignes (absente = en service)."""
    hors_service = {etat.ligne_id for etat in etats_lignes if not etat.en_service}
    aretes = [
        Arete(ligne.id, ligne.poste_a, ligne.poste_b)
        for ligne in reseau.lignes
        if ligne.id not in hors_service
    ]
    return sources_isolees([p.id for p in reseau.postes], aretes, reseau.ids_sources)


def verifier_regles(
    configuration: Configuration,
    reseau_simule: ConfigReseau,
    reels: Sequence[EtatLigne],
    simules: Sequence[EtatLigne],
) -> None:
    """Refuse le scénario s'il isole une source qui ne l'était pas dans la situation réelle.

    Une source déjà isolée par les travaux réels ne bloque donc pas la simulation.

    Raises:
        ErreurSimulation: avec le message de ``contraintes.yaml › simulation``.
    """
    regles = configuration.contraintes.simulation
    if not regles.interdire_isolement_source:
        return
    deja_isolees = sources_isolees_dans(configuration.reseau, reels)
    nouvelles = sorted(sources_isolees_dans(reseau_simule, simules) - deja_isolees)
    if nouvelles:
        postes = reseau_simule.postes_par_id
        raise ErreurSimulation(
            " ".join(
                regles.message_source_isolee.format(id=source, nom=postes[source].nom)
                for source in nouvelles
            )
        )


def _secours_avec_postes_ajoutes(
    contexte: ContexteSecours | None, postes_ajoutes: Sequence[PosteAjoute]
) -> ContexteSecours | None:
    """Complète les consommations de la semaine avec celles saisies pour les postes ajoutés."""
    saisies = {p.id: p.consommation_mw for p in postes_ajoutes if p.consommation_mw is not None}
    if contexte is None or not saisies:
        return contexte
    return replace(contexte, consommations={**contexte.consommations, **saisies})


# --- Point d'entrée --------------------------------------------------------------------------


def simuler(
    connexion: sqlite3.Connection,
    configuration: Configuration,
    instant: datetime,
    maintenant: datetime,
    *,
    hors_service: Collection[str] = (),
    en_service: Collection[str] = (),
    lignes_sinistrees: Collection[str] = (),
    postes_ajoutes: Sequence[PosteAjoute] = (),
    lignes_ajoutees: Sequence[LigneAjoutee] = (),
    relief: FournisseurRelief | None = None,
) -> EtatReseau:
    """Situation du réseau à l'instant, après application du scénario.

    Les lignes sinistrées (catastrophe naturelle) sont hors service comme les autres, mais
    échappent à la règle « ne pas isoler une source » : une catastrophe ne se décide pas.

    Le coût indicatif des lignes ajoutées est estimé (``relief`` : fournisseur de profil
    altimétrique, par défaut l'API IGN de couts.yaml ; utile pour les tests).

    Raises:
        ErreurSimulation: scénario incohérent ou contraire aux règles d'exploitation.
    """
    if source_observee(instant, maintenant, configuration) is None:
        raise ErreurSimulation("Aucune donnée d'état à cet instant.")
    reseau_simule = etendre_reseau(configuration.reseau, postes_ajoutes, lignes_ajoutees)
    configuration_simulee = configuration.model_copy(update={"reseau": reseau_simule})

    reels = etats_lus_en_base(connexion, configuration, instant, maintenant)
    ajoutees = [
        _etat_simule(
            ligne.id, configuration.etats.etat_par_defaut, configuration.etats, ANNOTATION_AJOUT
        )
        for ligne in lignes_ajoutees
    ]
    simules = appliquer_scenario(
        [*reels, *ajoutees],
        configuration_simulee,
        hors_service=hors_service,
        en_service=en_service,
    )
    verifier_regles(configuration, reseau_simule, reels, simules)
    if lignes_sinistrees:
        simules = appliquer_scenario(simules, configuration_simulee, hors_service=lignes_sinistrees)
    try:
        estimations = estimer_lignes(lignes_ajoutees, reseau_simule, configuration.couts, relief)
    except ErreurEstimation as erreur:
        raise ErreurSimulation(str(erreur)) from erreur
    etat = composer_etat_reseau(
        instant,
        maintenant,
        simules,
        configuration_simulee,
        textes=depot.lire_contraintes_texte(connexion),
        secours=_secours_avec_postes_ajoutes(
            contexte_secours(connexion, configuration_simulee, instant), postes_ajoutes
        ),
        simulation=bool(
            hors_service or en_service or lignes_sinistrees or postes_ajoutes or lignes_ajoutees
        ),
    )
    return etat.model_copy(update={"estimations": estimations})
