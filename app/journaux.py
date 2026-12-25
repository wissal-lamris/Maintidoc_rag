"""Étape 4 : journalisation minimale, sans secrets.

Un filtre masque dans tous les messages de log les clés d'accès, le jeton du bot Telegram et le secret
d'approbation, même s'ils apparaissent par erreur (message d'exception, URL...). La table `journal`
de la base de maintenance n'enregistre déjà que l'identifiant de l'utilisateur, jamais sa clé.
"""
import logging
import os
import re

MASQUE = "***"
_MOTIFS = [
    re.compile(r"cle-[\w-]+"),                                  # clés d'accès MaintiDoc
    re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b"),             # jeton d'un bot Telegram
    re.compile(r"(?i)(x-api-key['\"]?\s*[:=]\s*['\"]?)[^\s'\",}]+"),  # en-tête X-API-Key
]


def masquer(texte: str) -> str:
    texte = str(texte)
    for nom in ("MAINTIDOC_APPROVAL_SECRET", "TELEGRAM_BOT_TOKEN"):
        valeur = os.getenv(nom, "")
        if len(valeur) >= 8:
            texte = texte.replace(valeur, MASQUE)
    texte = _MOTIFS[0].sub(MASQUE, texte)
    texte = _MOTIFS[1].sub(MASQUE, texte)
    return _MOTIFS[2].sub(lambda m: m.group(1) + MASQUE, texte)


class FiltreSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        propre = masquer(message)
        if propre != message:
            record.msg, record.args = propre, ()
        if record.exc_info and record.exc_info[1] is not None:  # traces d'erreur
            record.exc_text = masquer(logging.Formatter().formatException(record.exc_info))
            record.exc_info = None
        return True


def installer_filtre() -> None:
    """Ajoute le filtre aux journaux de l'application, d'uvicorn et du bot."""
    filtre = FiltreSecrets()
    for nom in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "maintidoc", "maintidoc.bot", "telegram", "httpx"):
        journal = logging.getLogger(nom)
        if not any(isinstance(f, FiltreSecrets) for f in journal.filters):
            journal.addFilter(filtre)
        for h in journal.handlers:
            if not any(isinstance(f, FiltreSecrets) for f in h.filters):
                h.addFilter(filtre)
