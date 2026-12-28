"""Client de l'API : ce que l'interface Streamlit utilise pour parler à l'API FastAPI."""
import json

import requests

from app.config import API_URL, PUBLIC_API_URL

QUESTION_TIMEOUT = 900   # une réponse de l'agent peut prendre plusieurs minutes sur CPU
INDEX_TIMEOUT = 3600     # l'indexation d'un PDF avec beaucoup d'images peut être longue


class APIError(Exception):
    pass


def _call(method: str, path: str, timeout: float = 30, **kwargs):
    try:
        response = requests.request(method, f"{API_URL}{path}", timeout=(5, timeout), **kwargs)
    except requests.ConnectionError as e:
        raise APIError(f"L'API ne répond pas sur {API_URL}. Lancez-la avec : uvicorn api:app --port 8000 "
                       "(ou : docker compose up)") from e
    except requests.Timeout as e:
        raise APIError("L'API met trop de temps à répondre (premier chargement des modèles ou Qwen occupé). "
                       "Patientez un peu, puis rechargez la page.") from e
    if response.status_code == 429:
        raise APIError("Trop de requêtes en peu de temps : patientez une minute, puis réessayez. (429)")
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise APIError(f"Erreur de l'API ({response.status_code}) : {detail}")
    return response.json()


def sante() -> dict:
    return _call("GET", "/sante", timeout=5)


def documents(cle: str) -> dict:
    # Le premier appel charge les bibliothèques et le modèle BGE-M3 côté API : il peut être long
    return _call("GET", "/documents", timeout=180, headers={"X-API-Key": cle})


def indexer(nom: str, contenu: bytes, cle: str) -> dict:
    return _call("POST", "/documents", timeout=INDEX_TIMEOUT,
                 files={"pdf": (nom, contenu, "application/pdf")}, headers={"X-API-Key": cle})


def supprimer(nom: str, cle: str) -> dict:
    return _call("DELETE", f"/documents/{nom}", headers={"X-API-Key": cle})


def poser_question(question: str, historique: list[dict], cle: str, document: str | None = None,
                   photo: tuple[str, bytes] | None = None) -> dict:
    files = {"photo": (photo[0], photo[1])} if photo else None
    data = {"question": question, "historique": json.dumps(historique), "document": document or ""}
    return _call("POST", "/questions", timeout=QUESTION_TIMEOUT, data=data, files=files,
                 headers={"X-API-Key": cle})


# ---------- Étape 3 : assistant (workflow LangGraph) et approbation des tickets ----------
def utilisateur(cle: str) -> dict:
    """Compte correspondant à une clé d'accès (erreur 401 si la clé est inconnue)."""
    return _call("GET", "/utilisateur", timeout=15, headers={"X-API-Key": cle})


def assistant(question: str, historique: list[dict], cle: str, document: str | None = None,
              photo: tuple[str, bytes] | None = None) -> dict:
    files = {"photo": (photo[0], photo[1])} if photo else None
    data = {"question": question, "historique": json.dumps(historique), "document": document or ""}
    return _call("POST", "/assistant", timeout=QUESTION_TIMEOUT, data=data, files=files,
                 headers={"X-API-Key": cle})


def approuver(thread_id: str, approuve: bool, cle: str, titre: str = "", description: str = "") -> dict:
    data = {"thread_id": thread_id, "approuve": str(approuve).lower(), "titre": titre, "description": description}
    return _call("POST", "/assistant/approbation", timeout=QUESTION_TIMEOUT, data=data,
                 headers={"X-API-Key": cle})


def historique(equipement: str, cle: str) -> dict:
    """Historique des interventions d'un équipement (rapide : pas de modèle de langage)."""
    return _call("GET", f"/equipements/{equipement}/historique", timeout=60, headers={"X-API-Key": cle})


def tickets_ouverts(equipement: str, cle: str) -> dict:
    """Tickets ouverts d'un équipement."""
    return _call("GET", f"/equipements/{equipement}/tickets", timeout=60, headers={"X-API-Key": cle})


def ticket_pdf(ticket_id: str, cle: str) -> bytes:
    """Fiche PDF d'un ticket (octets du fichier)."""
    try:
        r = requests.get(f"{API_URL}/tickets/{ticket_id}/pdf", headers={"X-API-Key": cle}, timeout=(5, 60))
    except requests.RequestException as e:
        raise APIError(f"L'API ne répond pas sur {API_URL}.") from e
    if r.status_code >= 400:
        raise APIError(f"Erreur de l'API ({r.status_code}) : impossible de générer le PDF.")
    return r.content


def url_fichier(chemin: str) -> str:
    """Adresse d'une image servie par l'API (figure extraite ou photo jointe)."""
    return f"{PUBLIC_API_URL}/fichiers/{chemin}"
