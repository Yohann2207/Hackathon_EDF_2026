"""Outils communs aux tests (constructeurs d'objets de test)."""

from __future__ import annotations

from datetime import datetime

from backend.app.models.config import Configuration
from backend.app.models.domaine import EtatLigne, PeriodeEtat, Source

#: Instant « maintenant » commun aux tests (frontière historique / prévisionnel).
MAINTENANT = datetime(2026, 12, 10, 12, 0)


def date(texte: str) -> datetime:
    """Date ISO → datetime (lisibilité des tests)."""
    return datetime.fromisoformat(texte)


def periode(
    ligne_id: str,
    debut: str,
    fin: str | None,
    etat: str = "consignee",
    source: Source = Source.HISTORIQUE,
    annotation: str | None = None,
) -> PeriodeEtat:
    """Construit une période d'état à partir de dates ISO."""
    return PeriodeEtat(
        ligne_id=ligne_id,
        debut=date(debut),
        fin=date(fin) if fin else None,
        etat=etat,
        annotation=annotation,
        source=source,
    )


def etats_lignes(configuration: Configuration, **etats: str) -> list[EtatLigne]:
    """États de toutes les lignes : état par défaut, sauf ceux passés en argument.

    Exemple : ``etats_lignes(config, L02="consignee", L09="special")``.
    """
    resultat = []
    for ligne in configuration.reseau.lignes:
        etat = etats.get(ligne.id, configuration.etats.etat_par_defaut)
        resultat.append(
            EtatLigne(
                ligne_id=ligne.id,
                etat=etat,
                en_service=configuration.etats.est_en_service(etat),
                source=Source.HISTORIQUE,
            )
        )
    return resultat
