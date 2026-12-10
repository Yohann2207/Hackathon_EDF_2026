"""Authentification simple par identifiants configurés dans l'environnement."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time

NOM_COOKIE_SESSION = "htb_session"
DUREE_SESSION_SECONDES = 12 * 60 * 60


def _secret_session() -> bytes:
    secret = os.environ.get("HTB_SESSION_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise RuntimeError("HTB_SESSION_SECRET doit contenir au moins 32 octets.")
    return secret.encode("utf-8")


def verifier_configuration_authentification() -> None:
    """Échoue au démarrage si les identifiants ou le secret ne sont pas configurés."""
    if not os.environ.get("HTB_LOGIN_USERNAME", "").strip():
        raise RuntimeError("La variable HTB_LOGIN_USERNAME doit être définie.")
    if not os.environ.get("HTB_LOGIN_PASSWORD"):
        raise RuntimeError("La variable HTB_LOGIN_PASSWORD doit être définie.")
    _secret_session()


def identifiants_valides(username: str, mot_de_passe: str) -> bool:
    username_attendu = os.environ["HTB_LOGIN_USERNAME"].strip().casefold().encode("utf-8")
    mot_de_passe_attendu = os.environ["HTB_LOGIN_PASSWORD"].encode("utf-8")
    username_recu = username.strip().casefold().encode("utf-8")
    mot_de_passe_recu = mot_de_passe.encode("utf-8")
    return secrets.compare_digest(username_recu, username_attendu) and secrets.compare_digest(
        mot_de_passe_recu, mot_de_passe_attendu
    )


def creer_jeton_session() -> str:
    expiration = str(int(time.time()) + DUREE_SESSION_SECONDES)
    signature = hmac.new(_secret_session(), expiration.encode(), hashlib.sha256).hexdigest()
    return f"{expiration}.{signature}"


def session_valide(jeton: str | None) -> bool:
    if not jeton:
        return False
    expiration, separateur, signature = jeton.partition(".")
    if not separateur or len(expiration) > 12 or len(signature) != 64 or not expiration.isdecimal():
        return False
    try:
        secret = _secret_session()
    except RuntimeError:
        return False
    signature_attendue = hmac.new(secret, expiration.encode(), hashlib.sha256).hexdigest()
    return secrets.compare_digest(signature, signature_attendue) and int(expiration) > time.time()
