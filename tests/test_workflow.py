"""Tests du workflow LangGraph : routage, consultation MCP, approbation humaine, création et annulation.

Le modèle de langage et l'agent documentaire sont remplacés par des fonctions simples :
les tests vérifient l'orchestration, sans Ollama ni Qdrant.
Lancement :  python -m pytest tests -v
"""
import pytest

from app import workflow
from app.workflow import BrouillonTicket, detecter_equipement, detecter_intention

AHMED = {"id": "ahmed", "nom": "Ahmed Benali", "role": "technicien"}
YOUSSEF = {"id": "youssef", "nom": "Youssef Alaoui", "role": "consultant"}


@pytest.fixture(autouse=True)
def sans_modele(monkeypatch):
    monkeypatch.setattr(workflow, "rediger_brouillon", lambda question, m: BrouillonTicket(
        titre="Bruit anormal au palier de P2", description="Bruit métallique signalé par le technicien.",
        priorite="haute"))
    monkeypatch.setattr(workflow, "repondre_documentation", lambda q, h, s, p, r=None: {
        "answer": "Réponse documentaire [1]", "sources": [], "images": [], "tools": ["chercher_texte"],
        "trace": [{"outil": "chercher_texte", "argument": q, "resultat": "1 passage(s)"}]})


@pytest.mark.parametrize("question, intention, equipement", [
    ("Crée un ticket pour P2 : bruit anormal au palier", "ticket", "P2"),
    ("Ouvre une demande d'intervention sur le variateur 3", "ticket", "VF3"),
    ("Quel est l'historique de la pompe 1 ?", "historique", "P1"),
    ("Show me the open tickets for VF-2", "historique", "VF2"),
    ("Quel est le débit nominal de la pompe HM-160 ?", "documentation", None),
])
def test_analyse_de_la_demande(question, intention, equipement):
    assert detecter_intention(question) == intention
    assert detecter_equipement(question) == equipement


def test_question_documentaire():
    r = workflow.lancer("Quel est le débit nominal de la pompe HM-160 ?", AHMED, "cle-demo-ahmed")
    assert r["answer"] == "Réponse documentaire [1]"
    assert [t["outil"] for t in r["trace"]] == ["analyse", "chercher_texte"]


def test_historique_via_mcp():
    r = workflow.lancer("Historique du groupe P2", AHMED, "cle-demo-ahmed")
    assert r["statut"] == "termine"
    assert "cavitation" in r["answer"].lower() and "T-2026-0002" in r["answer"]


def test_clarification_si_equipement_manquant():
    r = workflow.lancer("Crée un ticket : fuite d'huile", AHMED, "cle-demo-ahmed")
    assert r["statut"] == "clarification"


def test_ticket_cree_seulement_apres_approbation():
    r = workflow.lancer("Crée un ticket pour P2 : bruit anormal au palier", AHMED, "cle-demo-ahmed")
    assert r["statut"] == "approbation_requise"  # le workflow est en pause
    assert r["approbation"]["equipement"] == "P2"
    assert workflow.en_attente(r["thread_id"])["id"] == "ahmed"

    from app import mcp_client
    avant = len(mcp_client.tickets_ouverts("cle-demo-ahmed", "P2")["tickets"])
    final = workflow.reprendre(r["thread_id"], approuve=True)
    assert final["statut"] == "termine" and final["ticket"]["approuve_par"] == "ahmed"
    assert len(mcp_client.tickets_ouverts("cle-demo-ahmed", "P2")["tickets"]) == avant + 1
    assert workflow.en_attente(r["thread_id"]) is None  # plus rien à approuver : pas de double création


def test_refus_ne_cree_rien():
    from app import mcp_client
    avant = len(mcp_client.tickets_ouverts("cle-demo-ahmed", "P2")["tickets"])
    r = workflow.lancer("Crée un ticket pour P2 : bruit anormal au palier", AHMED, "cle-demo-ahmed")
    final = workflow.reprendre(r["thread_id"], approuve=False)
    assert final["statut"] == "annule"
    assert len(mcp_client.tickets_ouverts("cle-demo-ahmed", "P2")["tickets"]) == avant


def test_contenu_corrige_avant_approbation():
    r = workflow.lancer("Crée un ticket pour P2 : bruit anormal au palier", AHMED, "cle-demo-ahmed")
    final = workflow.reprendre(r["thread_id"], approuve=True, titre="Bruit au palier côté pompe de P2",
                               description="Description corrigée par le technicien.")
    assert final["ticket"]["titre"] == "Bruit au palier côté pompe de P2"
    assert final["ticket"]["description"] == "Description corrigée par le technicien."


def test_consultant_bloque_par_le_serveur():
    r = workflow.lancer("Crée un ticket pour P2 : bruit anormal au palier", YOUSSEF, "cle-demo-youssef")
    final = workflow.reprendre(r["thread_id"], approuve=True)
    assert final["statut"] == "refuse" and "n'a pas le droit" in final["answer"]


def test_doublon_signale(monkeypatch):
    monkeypatch.setattr(workflow, "rediger_brouillon", lambda question, m: BrouillonTicket(
        titre="Prévenir le colmatage de la crépine", description="Nettoyage préventif.", priorite="moyenne"))
    r = workflow.lancer("Crée un ticket pour P2 : colmatage de la crépine", AHMED, "cle-demo-ahmed")
    assert [t["id"] for t in r["approbation"]["doublons"]] == ["T-2026-0002"]  # ticket déjà ouvert signalé
    workflow.reprendre(r["thread_id"], approuve=False)


def test_schema_du_graphe():
    schema = workflow.schema_mermaid()
    for noeud in ("analyser", "consulter_maintenance", "validation_humaine", "creer_ticket"):
        assert noeud in schema
