"""Étape 4 : limites d'appels et taille des entrées.

  - chaque utilisateur a droit à LIMITE_PAR_MINUTE demandes coûteuses par minute (questions, tickets,
    indexation) ; au-delà, l'API répond 429 « Trop de requêtes » ;
  - les questions, les photos et les PDF ont une taille maximale ; les fichiers doivent être de vrais
    PDF ou de vraies images (vérification des premiers octets, pas seulement de l'extension).
"""
import os
import threading
import time
from collections import deque

LIMITE_PAR_MINUTE = int(os.getenv("MAINTIDOC_LIMITE_MINUTE", "10"))
PHOTO_MAX_OCTETS = 10 * 1024 * 1024    # 10 Mo
PDF_MAX_OCTETS = 50 * 1024 * 1024      # 50 Mo

SIGNATURES_IMAGES = {b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}


class Limiteur:
    """Fenêtre glissante : au plus `nombre` appels par `fenetre` secondes pour chaque clé."""

    def __init__(self, nombre: int = LIMITE_PAR_MINUTE, fenetre: float = 60):
        self.nombre, self.fenetre = nombre, fenetre
        self._appels: dict[str, deque] = {}
        self._verrou = threading.Lock()

    def attente(self, cle: str) -> int:
        """0 si l'appel est autorisé (et il est compté), sinon le nombre de secondes à attendre."""
        maintenant = time.monotonic()
        with self._verrou:
            appels = self._appels.setdefault(cle, deque())
            while appels and maintenant - appels[0] >= self.fenetre:
                appels.popleft()
            if len(appels) >= self.nombre:
                return int(self.fenetre - (maintenant - appels[0])) + 1
            appels.append(maintenant)
            return 0

    def reinitialiser(self) -> None:
        with self._verrou:
            self._appels.clear()


LIMITEUR = Limiteur()


def extension_image(contenu: bytes) -> str | None:
    """Extension réelle d'une image d'après ses premiers octets (None si ce n'est pas un JPEG ou un PNG)."""
    for signature, extension in SIGNATURES_IMAGES.items():
        if contenu.startswith(signature):
            return extension
    return None


def est_un_pdf(contenu: bytes) -> bool:
    return contenu[:5] == b"%PDF-"
