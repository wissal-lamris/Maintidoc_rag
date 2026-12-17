"""Client MCP de MaintiDoc : appelle les outils du serveur MCP « maintenance » (transport stdio).

Pour chaque appel, le client lance le serveur (python -m mcp_server.server) avec la clé d'accès de
l'utilisateur dans son environnement : c'est le serveur qui authentifie et vérifie les droits.
Le modèle de langage ne voit jamais cette clé.

    application ──(clé de l'utilisateur)──> client MCP ──stdio / JSON-RPC──> serveur MCP ──> base SQLite
"""
import asyncio
import json
import os
import re
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

from app.config import ROOT

TIMEOUT = 60  # secondes


class MCPToolError(Exception):
    """Erreur renvoyée par un outil MCP (accès refusé, équipement inconnu, jeton invalide...)."""


def _parametres(cle_utilisateur: str) -> StdioServerParameters:
    env = get_default_environment()
    # Le serveur a besoin de la même configuration que l'application (secret, base, Python)
    for nom in ("MAINTIDOC_APPROVAL_SECRET", "MAINTIDOC_DB", "PYTHONPATH", "SYSTEMROOT", "PATH"):
        if os.getenv(nom):
            env[nom] = os.environ[nom]
    env["MAINTIDOC_USER_KEY"] = cle_utilisateur
    env["PYTHONIOENCODING"] = "utf-8"
    return StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"],
                                 env=env, cwd=str(ROOT))


def _lire_resultat(resultat) -> dict:
    texte = "\n".join(c.text for c in resultat.content if getattr(c, "type", "") == "text")
    if resultat.isError:
        texte = re.sub(r"^Error executing tool \w+: ", "", texte)  # message lisible pour l'utilisateur
        raise MCPToolError(texte or "Erreur de l'outil MCP.")
    if getattr(resultat, "structuredContent", None):
        donnees = resultat.structuredContent
        # FastMCP enveloppe parfois le résultat dans {"result": ...}
        return donnees.get("result", donnees) if isinstance(donnees, dict) else donnees
    return json.loads(texte)


async def _appeler(cle_utilisateur: str, outil: str, arguments: dict):
    async with stdio_client(_parametres(cle_utilisateur)) as (lecture, ecriture):
        async with ClientSession(lecture, ecriture) as session:
            await session.initialize()
            return await session.call_tool(outil, arguments)


async def _lister(cle_utilisateur: str) -> list[dict]:
    async with stdio_client(_parametres(cle_utilisateur)) as (lecture, ecriture):
        async with ClientSession(lecture, ecriture) as session:
            await session.initialize()
            outils = await session.list_tools()
            return [{"nom": o.name, "description": o.description, "parametres": o.inputSchema}
                    for o in outils.tools]


def appeler_outil(cle_utilisateur: str, outil: str, arguments: dict) -> dict:
    """Appelle un outil du serveur MCP et renvoie son résultat (dict). Lève MCPToolError en cas de refus."""
    resultat = asyncio.run(asyncio.wait_for(_appeler(cle_utilisateur, outil, arguments), TIMEOUT))
    # Le résultat est lu après la fermeture de la connexion : une erreur d'outil reste une MCPToolError simple
    return _lire_resultat(resultat)


def lister_outils(cle_utilisateur: str) -> list[dict]:
    """Outils exposés par le serveur MCP (nom, description, schéma des paramètres)."""
    return asyncio.run(asyncio.wait_for(_lister(cle_utilisateur), TIMEOUT))


# Raccourcis pour les 3 outils
def historique(cle: str, equipement: str) -> dict:
    return appeler_outil(cle, "get_equipment_history", {"equipment_id": equipement})


def tickets_ouverts(cle: str, equipement: str) -> dict:
    return appeler_outil(cle, "get_open_tickets", {"equipment_id": equipement})


def creer_ticket(cle: str, equipement: str, titre: str, description: str, jeton: str) -> dict:
    return appeler_outil(cle, "create_ticket", {"equipment_id": equipement, "title": titre,
                                                "description": description, "approval_token": jeton})
