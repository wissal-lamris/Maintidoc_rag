"""API de MaintiDoc (FastAPI) : tout le travail se fait ici, l'interface Streamlit ne fait qu'afficher.

    Interface Streamlit  ──HTTP──>  API FastAPI  ──>  workflow LangGraph ──> agent RAG (Qdrant, Qwen)
                                                                       └──> client MCP ──> serveur MCP maintenance

Étape 3 : les routes /assistant et /equipements exigent l'en-tête X-API-Key (clé d'accès de l'utilisateur).
Étape 4 : toutes les routes, sauf /sante et /fichiers, exigent cette clé ; limites d'appels (429),
taille et type des fichiers vérifiés, documents filtrés selon le rôle, secrets masqués dans les journaux.

Lancement (depuis le dossier du projet, Docker et Ollama ouverts) :
    uvicorn api:app --port 8000
Documentation interactive de l'API : http://127.0.0.1:8000/docs
"""
import json
import logging
import os
import time
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from app.autorisations import document_autorise
from app.config import LLM_MODEL, PDF_DIR, ROOT, VISION_MODEL
from app.garde_fous import LONGUEUR_MAX_QUESTION, detecter_injection, message_blocage
from app.journaux import installer_filtre
from app.limites import LIMITEUR, PDF_MAX_OCTETS, PHOTO_MAX_OCTETS, est_un_pdf, extension_image

installer_filtre()  # aucune clé ni aucun jeton dans les journaux
log = logging.getLogger("maintidoc")
if os.getenv("MAINTIDOC_APPROVAL_SECRET", "") in ("", "secret-de-demo-a-changer", "change-moi-secret-maintidoc"):
    log.warning("MAINTIDOC_APPROVAL_SECRET a sa valeur de démonstration : changez-la dans le fichier .env "
                "avant un vrai déploiement.")

DATA_DIR = (ROOT / "data").resolve()
UPLOAD_DIR = DATA_DIR / "uploads"  # photos jointes aux questions

app = FastAPI(title="MaintiDoc API",
              description="RAG agentique multimodal, workflow LangGraph et service de maintenance via MCP.")


def utilisateur_connecte(x_api_key: str | None = Header(None, alias="X-API-Key")) -> tuple[dict, str]:
    """Authentifie l'utilisateur avec sa clé d'accès (en-tête X-API-Key)."""
    from mcp_server.database import authentifier
    utilisateur = authentifier(x_api_key)
    if utilisateur is None:
        raise HTTPException(401, "Clé d'accès manquante ou inconnue (en-tête X-API-Key).")
    return utilisateur, x_api_key


def utilisateur_limite(auth: tuple = Depends(utilisateur_connecte)) -> tuple[dict, str]:
    """Comme utilisateur_connecte, avec une limite d'appels par utilisateur (routes coûteuses)."""
    attente = LIMITEUR.attente(auth[0]["id"])
    if attente:
        raise HTTPException(429, f"Trop de requêtes : réessayez dans {attente} s.",
                            headers={"Retry-After": str(attente)})
    return auth


def _a_le_droit(utilisateur: dict, droit: str) -> bool:
    from mcp_server.database import PERMISSIONS
    return droit in PERMISSIONS.get(utilisateur["role"], set())


def _verifier_question(question: str, document: str, utilisateur: dict) -> None:
    if len(question) > LONGUEUR_MAX_QUESTION:
        raise HTTPException(422, f"Question trop longue (maximum {LONGUEUR_MAX_QUESTION} caractères).")
    if document and not document_autorise(document, utilisateur["role"]):
        raise HTTPException(403, "Accès refusé : ce document n'est pas autorisé pour votre rôle.")


def _enregistrer_photo(photo: UploadFile | None) -> Path | None:
    """Enregistre une photo jointe, après avoir vérifié sa taille et que c'est une vraie image."""
    if photo is None or not photo.filename:
        return None
    contenu = photo.file.read(PHOTO_MAX_OCTETS + 1)
    if len(contenu) > PHOTO_MAX_OCTETS:
        raise HTTPException(413, "Photo trop lourde (maximum 10 Mo).")
    extension = extension_image(contenu)
    if extension is None:
        raise HTTPException(415, "Seules les photos JPEG et PNG sont acceptées.")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved = UPLOAD_DIR / f"{int(time.time())}_{uuid.uuid4().hex[:8]}{extension}"  # nom choisi par l'API
    saved.write_bytes(contenu)
    return saved


@app.get("/sante")
def sante():
    """Vérifie que l'API tourne et indique la configuration utilisée."""
    from app.versions import versions
    return {"statut": "ok", "base_vectorielle": "Qdrant", "llm": LLM_MODEL, "vision": VISION_MODEL,
            "workflow": "LangGraph", "mcp": "maintidoc-maintenance", "versions": versions()}


@app.get("/documents")
def documents(auth: tuple = Depends(utilisateur_connecte)):
    """Documents indexés (ceux que le rôle peut lire) et nombre de passages, tableaux et images."""
    from app.indexing import base_stats
    try:
        stats = base_stats()
    except Exception as e:
        raise HTTPException(503, f"Qdrant injoignable : {e}") from e
    stats["sources"] = [d for d in stats["sources"] if document_autorise(d, auth[0]["role"])]
    return stats


@app.post("/recherche")
def recherche(question: str = Form(...), top_k: int = Form(4), auth: tuple = Depends(utilisateur_connecte)):
    """Recherche seule (sans modèle de langage) : BGE-M3 + BM25 fusionnés par RRF, puis reranker fine-tuné,
    parmi les documents autorisés pour le rôle. Utilisée par l'évaluation (qualité de la recherche)."""
    _verifier_question(question, "", auth[0])
    from app.recherche_hybride import rechercher
    role = auth[0]["role"]
    resultats = []
    for p in rechercher(question, top_k=max(1, min(top_k, 10)) + 2):  # un peu plus, au cas où des passages sont filtrés
        if document_autorise(p["source"], role):
            resultats.append({"source": p["source"], "page": p["page"], "type": p["type"],
                              "score": round(float(p["score"]), 4), "via": p["via"]})
    return {"question": question, "resultats": resultats[:max(1, min(top_k, 10))]}


@app.post("/documents")
def indexer(pdf: UploadFile = File(...), auth: tuple = Depends(utilisateur_limite)):
    """Enregistre un PDF puis l'indexe : texte, tableaux, descriptions d'images (BGE-M3) et CLIP."""
    if not _a_le_droit(auth[0], "gerer_documents"):
        raise HTTPException(403, f"Accès refusé : le rôle « {auth[0]['role']} » ne peut pas ajouter de document.")
    if not pdf.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Seuls les fichiers PDF sont acceptés.")
    contenu = pdf.file.read(PDF_MAX_OCTETS + 1)
    if len(contenu) > PDF_MAX_OCTETS:
        raise HTTPException(413, "PDF trop lourd (maximum 50 Mo).")
    if not est_un_pdf(contenu):
        raise HTTPException(415, "Ce fichier n'est pas un vrai PDF.")
    from app.clip_images import index_images_clip
    from app.indexing import index_pdf
    pdf_path = PDF_DIR / Path(pdf.filename).name
    pdf_path.write_bytes(contenu)
    start = time.time()
    bilan = index_pdf(pdf_path)
    bilan["images_clip"] = index_images_clip(pdf_path)
    bilan["secondes"] = round(time.time() - start)
    return bilan


@app.delete("/documents/{nom}")
def supprimer(nom: str, auth: tuple = Depends(utilisateur_connecte)):
    """Supprime un document : ses morceaux, ses vecteurs CLIP, ses images et le fichier PDF."""
    if not _a_le_droit(auth[0], "gerer_documents"):
        raise HTTPException(403, f"Accès refusé : le rôle « {auth[0]['role']} » ne peut pas supprimer de document.")
    from app.indexing import delete_document
    delete_document(Path(nom).name)
    return {"supprime": nom}


@app.post("/questions")
def questions(question: str = Form(...), historique: str = Form("[]"), document: str = Form(""),
              photo: UploadFile | None = File(None), auth: tuple = Depends(utilisateur_limite)):
    """Pose une question à l'agent RAG (sans workflow). Facultatif : historique (JSON), document, photo."""
    _verifier_question(question, document, auth[0])
    motifs = detecter_injection(question)
    if motifs:
        return {"question": question, "answer": message_blocage(motifs), "sources": [], "images": [],
                "tools": ["garde-fou"], "statut": "bloque", "photo": None, "secondes": 0}
    from app.agent import ask
    photo_path = _enregistrer_photo(photo)
    start = time.time()
    result = ask(question, json.loads(historique), source=document or None,
                 photo=str(photo_path) if photo_path else None, role=auth[0]["role"])
    result["secondes"] = round(time.time() - start)
    result["photo"] = photo_path.relative_to(ROOT).as_posix() if photo_path else None
    return result


# ---------- Étape 3 : workflow LangGraph, service de maintenance (MCP), approbation humaine ----------
@app.get("/utilisateur")
def moi(auth: tuple = Depends(utilisateur_connecte)):
    """Utilisateur correspondant à la clé d'accès."""
    return auth[0]


@app.post("/assistant")
def assistant(question: str = Form(...), historique: str = Form("[]"), document: str = Form(""),
              photo: UploadFile | None = File(None), auth: tuple = Depends(utilisateur_limite)):
    """Point d'entrée de l'assistant : question documentaire, historique d'un équipement ou demande de ticket.
    Une demande de ticket renvoie statut = "approbation_requise" et un brouillon à approuver."""
    from app import workflow
    utilisateur, cle = auth
    _verifier_question(question, document, utilisateur)
    photo_path = _enregistrer_photo(photo)
    start = time.time()
    result = workflow.lancer(question, utilisateur, cle, json.loads(historique), source=document or None,
                             photo=str(photo_path) if photo_path else None)
    result["secondes"] = round(time.time() - start)
    result["photo"] = photo_path.relative_to(ROOT).as_posix() if photo_path else None
    return result


@app.post("/assistant/approbation")
def approbation(thread_id: str = Form(...), approuve: bool = Form(...), titre: str = Form(""),
                description: str = Form(""), auth: tuple = Depends(utilisateur_limite)):
    """Approuve ou refuse le brouillon de ticket d'une conversation en pause. Le titre et la description
    envoyés (éventuellement corrigés) sont exactement ceux qui seront signés puis créés."""
    from app import workflow
    utilisateur, _ = auth
    auteur = workflow.en_attente(thread_id)
    if auteur is None:
        raise HTTPException(409, "Aucun ticket en attente d'approbation pour cette conversation (déjà traité ?).")
    if auteur["id"] != utilisateur["id"]:
        raise HTTPException(403, "Seul l'auteur de la demande peut approuver ce ticket.")
    start = time.time()
    result = workflow.reprendre(thread_id, approuve, titre or None, description or None)
    result["secondes"] = round(time.time() - start)
    return result


def _maintenance(appel, cle: str, equipement: str) -> dict:
    from app.mcp_client import MCPToolError
    try:
        return appel(cle, equipement)
    except MCPToolError as e:
        raise HTTPException(404 if "inconnu" in str(e) else 403, str(e)) from e


@app.get("/equipements/{equipement}/historique")
def historique_equipement(equipement: str, auth: tuple = Depends(utilisateur_connecte)):
    """Historique des interventions d'un équipement (via le serveur MCP)."""
    from app import mcp_client
    return _maintenance(mcp_client.historique, auth[1], equipement)


@app.get("/equipements/{equipement}/tickets")
def tickets_equipement(equipement: str, auth: tuple = Depends(utilisateur_connecte)):
    """Tickets ouverts d'un équipement (via le serveur MCP)."""
    from app import mcp_client
    return _maintenance(mcp_client.tickets_ouverts, auth[1], equipement)


@app.get("/tickets/{ticket_id}/pdf")
def ticket_pdf(ticket_id: str, auth: tuple = Depends(utilisateur_connecte)):
    """Fiche PDF d'un ticket (réservée aux utilisateurs qui ont le droit de lire les tickets)."""
    from app.ticket_pdf import ticket_pdf as fiche
    from mcp_server import database as db
    utilisateur, _ = auth
    if "lire_tickets" not in db.PERMISSIONS.get(utilisateur["role"], set()):
        raise HTTPException(403, "Accès refusé.")
    t = db.ticket(ticket_id)
    if t is None:
        raise HTTPException(404, f"Ticket inconnu : {ticket_id}")
    return Response(fiche(t, db.equipement(t["equipement_id"])), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{ticket_id}.pdf"'})


@app.get("/fichiers/{chemin:path}")
def fichier(chemin: str):
    """Renvoie une image du dossier data/ (figures extraites ou photos jointes)."""
    path = (ROOT / chemin).resolve()
    if not path.is_relative_to(DATA_DIR) or not path.is_file() or \
            path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        raise HTTPException(404, "Fichier introuvable.")
    return FileResponse(path)
