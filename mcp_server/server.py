"""Serveur MCP « maintenance » de MaintiDoc (FastMCP, transport stdio).

Il simule le service de maintenance de la station et expose 3 outils :
    get_equipment_history(equipment_id)                                   lecture
    get_open_tickets(equipment_id)                                        lecture
    create_ticket(equipment_id, title, description, approval_token)       écriture, après approbation humaine

Identité : le client MCP lance ce serveur avec la clé d'accès de l'utilisateur dans la variable
d'environnement MAINTIDOC_USER_KEY. Le serveur authentifie la clé et vérifie les droits du rôle
à CHAQUE appel : le modèle de langage ne voit jamais la clé et ne peut pas changer d'identité.

Lancement manuel (pour tester avec l'inspecteur MCP) :
    python -m mcp_server.server
"""
import os

from mcp.server.fastmcp import FastMCP

from mcp_server import database as db
from mcp_server.securite import verifier_jeton

mcp = FastMCP("maintidoc-maintenance")


def _utilisateur(droit: str, outil: str, equipement: str | None) -> dict:
    """Authentifie l'appelant et vérifie qu'il a le droit demandé (sinon PermissionError)."""
    utilisateur = db.authentifier(os.getenv("MAINTIDOC_USER_KEY"))
    if utilisateur is None:
        db.journaliser(None, outil, equipement, "refusé : clé d'accès inconnue")
        raise PermissionError("Accès refusé : clé d'accès inconnue.")
    if droit not in db.PERMISSIONS.get(utilisateur["role"], set()):
        db.journaliser(utilisateur["id"], outil, equipement, f"refusé : rôle {utilisateur['role']}")
        raise PermissionError(f"Accès refusé : le rôle « {utilisateur['role']} » n'a pas le droit « {droit} ».")
    return utilisateur


def _equipement(equipment_id: str, utilisateur: dict, outil: str) -> dict:
    eq = db.equipement(db.normaliser_equipement(equipment_id))
    if eq is None:
        db.journaliser(utilisateur["id"], outil, equipment_id, "refusé : équipement inconnu")
        raise ValueError(f"Équipement inconnu : {equipment_id}. Repères valides : {', '.join(db.ids_equipements())}.")
    return eq


@mcp.tool()
def get_equipment_history(equipment_id: str) -> dict:
    """Historique des interventions d'un équipement de la station (repère : P1, P2, P3, M1, VF1, TR1...),
    de la plus récente à la plus ancienne."""
    utilisateur = _utilisateur("lire_historique", "get_equipment_history", equipment_id)
    eq = _equipement(equipment_id, utilisateur, "get_equipment_history")
    historique = db.interventions(eq["id"], limite=10)
    db.journaliser(utilisateur["id"], "get_equipment_history", eq["id"], f"{len(historique)} intervention(s)")
    return {"equipement": eq, "interventions": historique}


@mcp.tool()
def get_open_tickets(equipment_id: str) -> dict:
    """Tickets de maintenance encore ouverts pour un équipement de la station."""
    utilisateur = _utilisateur("lire_tickets", "get_open_tickets", equipment_id)
    eq = _equipement(equipment_id, utilisateur, "get_open_tickets")
    tickets = db.tickets_ouverts(eq["id"])
    db.journaliser(utilisateur["id"], "get_open_tickets", eq["id"], f"{len(tickets)} ticket(s) ouvert(s)")
    return {"equipement": eq["id"], "tickets": tickets}


@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str) -> dict:
    """Crée un ticket de maintenance. Exige un jeton d'approbation humaine valide, émis pour
    l'utilisateur connecté et pour ce titre et cette description exacts. Un même brouillon
    n'est jamais créé deux fois (idempotence)."""
    utilisateur = _utilisateur("creer_ticket", "create_ticket", equipment_id)
    eq = _equipement(equipment_id, utilisateur, "create_ticket")
    try:
        brouillon_id = verifier_jeton(approval_token, utilisateur["id"], eq["id"], title, description)
    except PermissionError as e:
        db.journaliser(utilisateur["id"], "create_ticket", eq["id"], f"refusé : {e}")
        raise
    existant = db.ticket_par_cle(brouillon_id)
    if existant:  # idempotence : le brouillon a déjà donné un ticket
        db.journaliser(utilisateur["id"], "create_ticket", eq["id"], f"déjà créé : {existant['id']}")
        return {"ticket": existant, "deja_cree": True}
    ticket = db.inserer_ticket(eq["id"], title, description, utilisateur["id"], brouillon_id)
    db.journaliser(utilisateur["id"], "create_ticket", eq["id"], f"créé : {ticket['id']}")
    return {"ticket": ticket, "deja_cree": False}


if __name__ == "__main__":
    db.initialiser()
    mcp.run(transport="stdio")
