"""Étape 2 : recherche hybride (BGE-M3 + mots-clés BM25, fusion RRF) et reranker fine-tuné.

Trois temps, comme un bibliothécaire avec deux assistants :
  1. BGE-M3 trouve les passages qui ont le même SENS que la question (recherche vectorielle Qdrant) ;
  2. BM25 trouve ceux qui contiennent les mêmes MOTS (utile pour « A05 », « HM-160 », « F-OH »…) ;
  3. la fusion RRF (Reciprocal Rank Fusion) mélange les deux listes : un passage bien classé dans l'une OU
     l'autre remonte : score = somme de 1 / (60 + rang) ;
  4. le reranker fine-tuné sur le corpus (notebook Colab de l'étape 2) relit chaque candidat AVEC la question
     et remet les passages dans le bon ordre.
Sur les 59 questions réelles de l'évaluation, le reranker fine-tuné fait passer le bon passage en 1re position
de 85 % (BGE-M3 seul) à 98 % des cas (voir evaluation/finetuning/).

Sans le dossier du modèle (models/reranker_maintidoc), la recherche fonctionne quand même : fusion RRF seule.
"""
import math
import os
import re
import threading
import time
import unicodedata
from collections import Counter
from pathlib import Path

from app.config import ROOT, TEXT_COLLECTION

RERANKER_PATH = Path(os.getenv("RERANKER_PATH", ROOT / "models" / "reranker_maintidoc"))
RERANKER_ACTIF = os.getenv("RERANKER", "1") not in ("0", "false", "non")
CANDIDATS = int(os.getenv("RERANKER_CANDIDATS", "12"))   # passages relus par le reranker
RRF_K = 60
LONGUEUR_MAX = 320

MOTS_VIDES = {"le", "la", "les", "de", "des", "du", "un", "une", "et", "en", "est", "a", "au", "aux", "pour",
              "par", "sur", "dans", "que", "qui", "quel", "quelle", "quels", "quelles", "il", "elle", "on", "ce",
              "se", "sa", "son", "ses", "the", "of", "is", "what", "to", "in", "and", "faut", "doit", "comment"}


# ---------- BM25 (recherche par mots-clés), sur tous les passages de Qdrant ----------
def mots(texte: str) -> list[str]:
    """Mots en minuscules, sans accents ; garde les repères techniques (a05, hm-160, f-oh)."""
    texte = unicodedata.normalize("NFKD", texte.lower())
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return [m for m in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", texte) if m not in MOTS_VIDES and len(m) > 1]


class BM25:
    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.docs, self.k1, self.b = documents, k1, b
        self.longueurs = [len(d) for d in documents]
        self.moyenne = sum(self.longueurs) / max(1, len(documents))
        self.freqs = [Counter(d) for d in documents]
        presence = Counter(m for d in documents for m in set(d))
        n = len(documents)
        self.idf = {m: math.log(1 + (n - c + 0.5) / (c + 0.5)) for m, c in presence.items()}

    def scores(self, requete: list[str]) -> list[float]:
        resultat = []
        for f, longueur in zip(self.freqs, self.longueurs):
            s = 0.0
            for m in requete:
                if m in f:
                    tf = f[m]
                    s += self.idf[m] * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * longueur / self.moyenne))
            resultat.append(s)
        return resultat


_corpus = {"passages": [], "bm25": None, "date": 0.0}
_verrou = threading.Lock()


def _index_mots(ttl: float = 120) -> tuple[list[dict], BM25]:
    """Tous les passages de Qdrant et leur index BM25 (relus toutes les 2 minutes, pour voir les nouveaux PDF)."""
    with _verrou:
        if _corpus["bm25"] is None or time.time() - _corpus["date"] > ttl:
            from app.stores import all_chunks
            passages = all_chunks(TEXT_COLLECTION)
            _corpus.update(passages=passages, bm25=BM25([mots(p.get("text", "")) for p in passages]), date=time.time())
        return _corpus["passages"], _corpus["bm25"]


def recherche_mots(question: str, top_k: int, type_filter: str | None = None, source: str | None = None) -> list[dict]:
    passages, bm25 = _index_mots()
    scores = bm25.scores(mots(question))
    garder = [(s, p) for s, p in zip(scores, passages) if s > 0
              and (type_filter is None or p.get("type") == type_filter) and (source is None or p.get("source") == source)]
    garder.sort(key=lambda x: x[0], reverse=True)
    return [{"type": p.get("type"), "page": p.get("page"), "score": round(s, 4), "via": "BM25", "source": p.get("source"),
             "text": p.get("text", ""), "image_path": p.get("image_path")} for s, p in garder[:top_k]]


# ---------- Fusion RRF ----------
def cle(p: dict) -> tuple:
    return p.get("source"), p.get("page"), (p.get("text") or "")[:120]


def fusion_rrf(*listes: list[dict], k: int = RRF_K) -> list[dict]:
    """Reciprocal Rank Fusion : score = somme sur les listes de 1 / (k + rang)."""
    scores, passages, vias = {}, {}, {}
    for liste in listes:
        for rang, p in enumerate(liste, start=1):
            c = cle(p)
            scores[c] = scores.get(c, 0.0) + 1 / (k + rang)
            passages.setdefault(c, p)
            vias.setdefault(c, []).append(p.get("via", "?"))
    fusion = []
    for c in sorted(scores, key=scores.get, reverse=True):
        fusion.append({**passages[c], "score": round(scores[c], 5), "via": " + ".join(dict.fromkeys(vias[c]))})
    return fusion


# ---------- Reranker fine-tuné (cross-encoder) ----------
_reranker = {"modele": None, "tokenizer": None, "absent": False}


def reranker_disponible() -> bool:
    return RERANKER_ACTIF and (RERANKER_PATH / "config.json").exists()


def _charger():
    if _reranker["modele"] is None:
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        _reranker["tokenizer"] = AutoTokenizer.from_pretrained(RERANKER_PATH)
        _reranker["modele"] = AutoModelForSequenceClassification.from_pretrained(RERANKER_PATH).eval()
    return _reranker["modele"], _reranker["tokenizer"]


def scores_reranker(question: str, textes: list[str]) -> list[float]:
    """Score de pertinence de chaque passage pour la question (plus c'est haut, mieux c'est)."""
    import torch
    modele, tokenizer = _charger()
    with torch.no_grad():
        entree = tokenizer([question] * len(textes), textes, padding=True, truncation=True,
                           max_length=LONGUEUR_MAX, return_tensors="pt")
        return modele(**entree).logits.view(-1).tolist()


# ---------- Point d'entrée ----------
def rechercher(question: str, top_k: int = 3, type_filter: str | None = None, source: str | None = None) -> list[dict]:
    """Passages les plus utiles pour la question : BGE-M3 + BM25, fusion RRF, puis reranker fine-tuné."""
    from app.indexing import search
    dense = [{"type": r.node.metadata["type"], "page": r.node.metadata["page"], "score": r.score, "via": "BGE-M3",
              "source": r.node.metadata["source"], "text": r.node.get_content(),
              "image_path": r.node.metadata.get("image_path")}
             for r in search(question, top_k=CANDIDATS, type_filter=type_filter, source=source)]
    try:
        cles = recherche_mots(question, CANDIDATS, type_filter, source)
    except Exception:  # Qdrant illisible pour BM25 : on garde la recherche vectorielle seule
        cles = []
    candidats = fusion_rrf(dense, cles)[:CANDIDATS]
    if candidats and reranker_disponible():
        scores = scores_reranker(question, [p["text"] for p in candidats])
        candidats = [{**p, "score": round(s, 4), "via": f"{p['via']} → reranker"}
                     for s, p in sorted(zip(scores, candidats), key=lambda x: x[0], reverse=True)]
    return candidats[:top_k]
