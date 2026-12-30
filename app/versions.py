"""Étape 4 : versions des modèles et des prompts (versionnés avec le code, affichés par GET /sante).

Les bibliothèques Python ont leurs versions fixées dans requirements.txt ; l'image Docker de Qdrant
dans docker-compose.yml. Ici : les modèles et les consignes (prompts), pour qu'un résultat
puisse toujours être relié à la configuration exacte qui l'a produit.
"""
from app.config import CLIP_MODEL, EMBED_MODEL, LLM_MODEL, VISION_MODEL

# Changer cette date à chaque modification d'une consigne (agent, RAG, brouillon de ticket, garde-fous)
VERSION_PROMPTS = "2026-12-25"

# Empreintes des modèles Ollama utilisés pour les tests (commande : ollama list)
EMPREINTES_OLLAMA = {"qwen3.5:4b": "d8b0f5e9760c", "qwen2.5vl:3b": "fb90415cde1e"}

PROMPTS = {
    "agent RAG": "app/agent.py (SYSTEM_PROMPT)",
    "RAG simple (secours)": "app/rag.py (SYSTEM_PROMPT)",
    "brouillon de ticket": "app/workflow.py (rediger_brouillon)",
    "description des images": "app/describe.py",
    "garde-fous": "app/garde_fous.py (CONSIGNE_DONNEES_NON_FIABLES)",
}


def versions() -> dict:
    return {
        "prompts": VERSION_PROMPTS,
        "modeles": {
            "llm": {"nom": LLM_MODEL, "empreinte": EMPREINTES_OLLAMA.get(LLM_MODEL, "voir ollama list")},
            "vision": {"nom": VISION_MODEL, "empreinte": EMPREINTES_OLLAMA.get(VISION_MODEL, "voir ollama list")},
            "embeddings_texte": EMBED_MODEL,
            "embeddings_images": CLIP_MODEL,
            "reranker": "models/reranker_maintidoc (mmarco-mMiniLMv2-L12-H384-v1 fine-tuné sur Colab)",
        },
    }
