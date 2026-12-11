"""Tests du serveur MCP de maintenance : outils, contrôles d'accès, approbation et idempotence.

Lancement :  python -m pytest tests -v
Chaque test passe par le vrai client MCP (transport stdio), comme l'application.
"""
import base64
import json
import time

import pytest

from app import mcp_client
from app.mcp_client import MCPToolError
from mcp_server import securite

AHMED, SALMA, YOUSSEF = "cle-demo-ahmed", "cle-demo-salma", "cle-demo-youssef"


def test_le_serveur_expose_les_trois_outils():
    noms = {o["nom"] for o in mcp_client.lister_outils(AHMED)}
    assert noms == {"get_equipment_history", "get_open_tickets", "create_ticket"}


def test_historique_d_un_equipement():
    resultat = mcp_client.historique(AHMED, "p2")  # le repère est normalisé : p2 -> P2
    assert resultat["equipement"]["id"] == "P2"
    assert any("cavitation" in i["description"].lower() for i in resultat["interventions"])


def test_tickets_ouverts_seulement():
    tickets = mcp_client.tickets_ouverts(AHMED, "P2")["tickets"]
    assert [t["id"] for t in tickets] == ["T-2026-0002"]  # le ticket fermé T-2026-0004 n'apparaît pas


def test_cle_inconnue_refusee():
    with pytest.raises(MCPToolError, match="clé d'accès inconnue"):
        mcp_client.historique("cle-pirate", "P1")


def test_equipement_inconnu():
    with pytest.raises(MCPToolError, match="Équipement inconnu"):
        mcp_client.historique(AHMED, "P9")


def test_consultant_ne_peut_pas_creer_de_ticket():
    jeton = securite.creer_jeton("youssef", "P1", "Titre", "Description", "brouillon-1")
    with pytest.raises(MCPToolError, match="n'a pas le droit"):
        mcp_client.creer_ticket(YOUSSEF, "P1", "Titre", "Description", jeton)


def test_creation_puis_idempotence():
    jeton = securite.creer_jeton("ahmed", "P3", "Fuite au presse-étoupe", "Fuite goutte à goutte.", "brouillon-2")
    premier = mcp_client.creer_ticket(AHMED, "P3", "Fuite au presse-étoupe", "Fuite goutte à goutte.", jeton)
    second = mcp_client.creer_ticket(AHMED, "P3", "Fuite au presse-étoupe", "Fuite goutte à goutte.", jeton)
    assert premier["deja_cree"] is False
    assert second["deja_cree"] is True
    assert second["ticket"]["id"] == premier["ticket"]["id"]  # pas de doublon
    assert premier["ticket"]["approuve_par"] == "ahmed"


def test_contenu_modifie_apres_approbation_refuse():
    jeton = securite.creer_jeton("ahmed", "P1", "Titre approuvé", "Description approuvée", "brouillon-3")
    with pytest.raises(MCPToolError, match="ne correspond pas"):
        mcp_client.creer_ticket(AHMED, "P1", "Titre approuvé", "Description MODIFIÉE", jeton)


def test_jeton_d_un_autre_utilisateur_refuse():
    jeton = securite.creer_jeton("ahmed", "P1", "Titre", "Description", "brouillon-4")
    with pytest.raises(MCPToolError, match="autre utilisateur"):
        mcp_client.creer_ticket(SALMA, "P1", "Titre", "Description", jeton)


def test_jeton_expire_refuse():
    expiration = int(time.time()) - 60
    entete = base64.urlsafe_b64encode(json.dumps({"u": "ahmed", "b": "brouillon-5", "exp": expiration})
                                      .encode()).decode()
    signature = securite._signature("ahmed", "P1", "Titre", "Description", "brouillon-5", expiration)
    with pytest.raises(MCPToolError, match="expiré"):
        mcp_client.creer_ticket(AHMED, "P1", "Titre", "Description", f"{entete}.{signature}")


def test_le_journal_trace_les_refus():
    with pytest.raises(MCPToolError):
        mcp_client.historique("cle-pirate", "P1")
    from mcp_server import database as db
    with db.connexion() as con:
        lignes = con.execute("SELECT resultat FROM journal").fetchall()
    assert any("refusé" in l["resultat"] for l in lignes)
