"""Jeton d'approbation : la preuve qu'un humain a approuvé EXACTEMENT ce ticket.

Quand l'utilisateur approuve un brouillon, l'application signe (HMAC-SHA256, avec un secret partagé
entre l'application et le serveur MCP) :
    utilisateur | équipement | titre | description | identifiant du brouillon | date d'expiration

Le serveur MCP recalcule la signature avec l'utilisateur authentifié et le contenu reçu :
  - si le titre ou la description ont été modifiés après l'approbation  -> refus
  - si un autre utilisateur réutilise le jeton                           -> refus
  - si le jeton a expiré (15 minutes)                                    -> refus
  - si le même brouillon est envoyé deux fois                            -> le ticket existant est renvoyé
    (idempotence : la clé d'idempotence est l'identifiant du brouillon)
"""
import base64
import hashlib
import hmac
import json
import os
import time

from dotenv import load_dotenv

load_dotenv()

DUREE_VALIDITE = 15 * 60  # secondes


def _secret() -> bytes:
    secret = os.getenv("MAINTIDOC_APPROVAL_SECRET", "secret-de-demo-a-changer")
    return secret.encode("utf-8")


def _signature(utilisateur: str, equipement: str, titre: str, description: str, brouillon_id: str,
               expiration: int) -> str:
    message = "\n".join([utilisateur, equipement, titre, description, brouillon_id, str(expiration)])
    return hmac.new(_secret(), message.encode("utf-8"), hashlib.sha256).hexdigest()


def creer_jeton(utilisateur: str, equipement: str, titre: str, description: str, brouillon_id: str) -> str:
    """Jeton remis au serveur MCP après l'approbation humaine."""
    expiration = int(time.time()) + DUREE_VALIDITE
    entete = {"u": utilisateur, "b": brouillon_id, "exp": expiration}
    partie = base64.urlsafe_b64encode(json.dumps(entete).encode("utf-8")).decode("ascii")
    return f"{partie}.{_signature(utilisateur, equipement, titre, description, brouillon_id, expiration)}"


def verifier_jeton(jeton: str, utilisateur: str, equipement: str, titre: str, description: str) -> str:
    """Vérifie le jeton et renvoie l'identifiant du brouillon (clé d'idempotence).
    Lève PermissionError si le jeton est invalide, expiré ou émis pour un autre utilisateur."""
    try:
        partie, signature = jeton.split(".", 1)
        entete = json.loads(base64.urlsafe_b64decode(partie.encode("ascii")))
        brouillon_id, expiration, emis_pour = entete["b"], int(entete["exp"]), entete["u"]
    except Exception as e:
        raise PermissionError("Jeton d'approbation illisible.") from e
    if emis_pour != utilisateur:
        raise PermissionError("Jeton d'approbation émis pour un autre utilisateur.")
    if expiration < time.time():
        raise PermissionError("Jeton d'approbation expiré : faites approuver le ticket à nouveau.")
    attendu = _signature(utilisateur, equipement, titre, description, brouillon_id, expiration)
    if not hmac.compare_digest(attendu, signature):
        raise PermissionError("Le contenu du ticket ne correspond pas à celui qui a été approuvé.")
    return brouillon_id
