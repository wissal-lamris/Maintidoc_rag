"""Étape 4 : filtrage des documents selon les autorisations de l'utilisateur.

Certains documents sont réservés à certains rôles. Leurs extraits sont retirés AVANT d'être envoyés
à Qwen : le modèle ne peut donc ni les lire, ni les citer, même si la question les vise.
Exemple de démonstration : le rapport d'incident interne n'est accessible qu'aux techniciens ;
un consultant (Youssef) obtient « le document ne donne pas cette information ».
"""
from pathlib import Path

# Nom du PDF -> rôles autorisés. Un document absent de ce dictionnaire est accessible à tous les rôles.
DOCUMENTS_RESTREINTS: dict[str, set[str]] = {
    "09_rapport_incident_cavitation_P2.pdf": {"technicien"},  # rapport interne d'incident
}


def document_autorise(source: str | None, role: str | None) -> bool:
    """Vrai si le rôle peut lire ce document. role=None : appel interne (scripts, évaluation) sans filtre."""
    if role is None or not source:
        return True
    noms = [Path(n.strip()).name for n in str(source).split(",")]  # l'inventaire peut citer plusieurs PDF
    return all(role in DOCUMENTS_RESTREINTS.get(n, {role}) for n in noms)


def documents_interdits(role: str | None) -> set[str]:
    if role is None:
        return set()
    return {nom for nom, roles in DOCUMENTS_RESTREINTS.items() if role not in roles}


def filtrer(sources: list[dict], role: str | None) -> list[dict]:
    """Garde seulement les extraits des documents autorisés pour ce rôle."""
    return [s for s in sources if document_autorise(s.get("source"), role)]
