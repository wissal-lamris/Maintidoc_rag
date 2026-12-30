"""Étape 2 : recherche hybride (BGE-M3 + BM25, fusion RRF) et reranker fine-tuné, sans Qdrant ni modèle."""
import types

from app import recherche_hybride as rh

PASSAGES = [
    {"type": "tableau", "page": 1, "source": "07_guide_alarmes_automate.pdf",
     "text": "A05 Pression d'aspiration trop basse (< -0,10 bar) Risque de cavitation : réduire le débit"},
    {"type": "texte", "page": 1, "source": "01_dossier_technique_station_SP-Oulad_Saleh.pdf",
     "text": "Elle aspire l'eau traitée dans une bâche de 800 m³ ; les groupes sont permutés chaque lundi."},
    {"type": "tableau", "page": 1, "source": "02_notice_constructeur_pompe_HM-160.pdf",
     "text": "Débit nominal 160 m³/h Hauteur manométrique 49 m NPSH requis 4,2 m"},
]


def test_mots_garde_les_reperes_techniques():
    assert rh.mots("Que signifie l'alarme A05 sur la pompe HM-160 ?") == ["signifie", "alarme", "a05", "pompe", "hm-160"]
    assert "bache" in rh.mots("bâche")  # sans accents


def test_bm25_trouve_le_bon_passage():
    bm25 = rh.BM25([rh.mots(p["text"]) for p in PASSAGES])
    scores = bm25.scores(rh.mots("Quel est le volume de la bâche ?"))
    assert scores.index(max(scores)) == 1


def test_fusion_rrf():
    a = [{"source": "x", "page": 1, "text": "A", "via": "BGE-M3"}, {"source": "y", "page": 1, "text": "B", "via": "BGE-M3"}]
    b = [{"source": "y", "page": 1, "text": "B", "via": "BM25"}, {"source": "z", "page": 2, "text": "C", "via": "BM25"}]
    fusion = rh.fusion_rrf(a, b)
    assert fusion[0]["text"] == "B" and fusion[0]["via"] == "BGE-M3 + BM25"  # présent dans les deux listes
    assert abs(fusion[0]["score"] - (1 / 62 + 1 / 61)) < 1e-5 and len(fusion) == 3


def _faux_qdrant(monkeypatch):
    def search(question, top_k=3, type_filter=None, source=None):  # BGE-M3 « se trompe » : la bâche en dernier
        ordre = [PASSAGES[0], PASSAGES[2], PASSAGES[1]]
        return [types.SimpleNamespace(score=0.9 - i / 10, node=types.SimpleNamespace(
            metadata={k: v for k, v in p.items() if k != "text"}, get_content=lambda p=p: p["text"]))
            for i, p in enumerate(ordre) if type_filter in (None, p["type"])][:top_k]
    import app.indexing as indexing
    monkeypatch.setattr(indexing, "search", search, raising=False)
    monkeypatch.setattr(rh, "_index_mots", lambda ttl=120: (PASSAGES, rh.BM25([rh.mots(p["text"]) for p in PASSAGES])))


def test_rechercher_sans_reranker(monkeypatch):
    import sys
    sys.modules.setdefault("app.indexing", types.ModuleType("app.indexing"))
    _faux_qdrant(monkeypatch)
    monkeypatch.setattr(rh, "reranker_disponible", lambda: False)
    resultats = rh.rechercher("Quel est le volume de la bâche ?", top_k=2)
    assert resultats[0]["source"].startswith("01")  # BM25 a fait remonter le bon passage par la fusion RRF
    assert "BM25" in resultats[0]["via"]


def test_rechercher_avec_reranker(monkeypatch):
    import sys
    sys.modules.setdefault("app.indexing", types.ModuleType("app.indexing"))
    _faux_qdrant(monkeypatch)
    monkeypatch.setattr(rh, "reranker_disponible", lambda: True)
    monkeypatch.setattr(rh, "scores_reranker", lambda q, textes: [5.0 if "160 m³/h" in t else 0.0 for t in textes])
    resultats = rh.rechercher("Quel est le débit nominal de la pompe ?", top_k=1, type_filter="tableau")
    assert resultats[0]["source"].startswith("02") and resultats[0]["via"].endswith("reranker")


def test_sans_dossier_du_modele_pas_de_reranker(monkeypatch, tmp_path):
    monkeypatch.setattr(rh, "RERANKER_PATH", tmp_path / "absent")
    assert not rh.reranker_disponible()
