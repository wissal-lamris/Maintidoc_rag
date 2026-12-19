"""Tests de l'API : authentification par clé, approbation réservée à l'auteur de la demande.
Lancement :  python -m pytest tests -v
"""
import pytest
from fastapi.testclient import TestClient

import api
from app import workflow
from app.workflow import BrouillonTicket

client = TestClient(api.app)
AHMED, SALMA = {"X-API-Key": "cle-demo-ahmed"}, {"X-API-Key": "cle-demo-salma"}


@pytest.fixture(autouse=True)
def sans_modele(monkeypatch):
    monkeypatch.setattr(workflow, "rediger_brouillon", lambda question, m: BrouillonTicket(
        titre="Fuite d'huile au palier", description="Fuite constatée par le technicien.", priorite="haute"))


def test_cle_obligatoire():
    assert client.post("/assistant", data={"question": "Historique de P1"}).status_code == 401
    assert client.get("/equipements/P1/historique", headers={"X-API-Key": "fausse"}).status_code == 401


def test_historique_et_equipement_inconnu():
    assert client.get("/equipements/P1/historique", headers=AHMED).json()["equipement"]["id"] == "P1"
    assert client.get("/equipements/P9/tickets", headers=AHMED).status_code == 404


def test_approbation_reservee_a_l_auteur():
    r = client.post("/assistant", data={"question": "Crée un ticket pour P3 : fuite d'huile"}, headers=AHMED).json()
    assert r["statut"] == "approbation_requise"
    refus = client.post("/assistant/approbation", data={"thread_id": r["thread_id"], "approuve": "true"},
                        headers=SALMA)
    assert refus.status_code == 403  # Salma ne peut pas approuver la demande d'Ahmed
    ok = client.post("/assistant/approbation", data={"thread_id": r["thread_id"], "approuve": "true"},
                     headers=AHMED).json()
    assert ok["statut"] == "termine" and ok["ticket"]["equipement_id"] == "P3"
    encore = client.post("/assistant/approbation", data={"thread_id": r["thread_id"], "approuve": "true"},
                         headers=AHMED)
    assert encore.status_code == 409  # déjà traité : pas de second ticket


def test_fiche_pdf_du_ticket():
    r = client.get("/tickets/T-2026-0001/pdf", headers=AHMED)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert client.get("/tickets/T-9999-0001/pdf", headers=AHMED).status_code == 404
