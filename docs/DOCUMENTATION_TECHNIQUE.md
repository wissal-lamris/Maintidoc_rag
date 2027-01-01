# MaintiDoc — Documentation technique

Ce document décrit le fonctionnement interne de MaintiDoc : architecture, indexation, recherche,
fine-tuning, orchestration, MCP, sécurité, déploiement et évaluation, avec les paramètres exacts
utilisés dans le code. Pour l'installation et les captures d'écran, voir le [README](../README.md).

## Sommaire

1. [Architecture](#1-architecture)
2. [Modèles utilisés](#2-modèles-utilisés)
3. [Indexation des documents](#3-indexation-des-documents)
4. [Recherche hybride et reranker](#4-recherche-hybride-et-reranker)
5. [Fine-tuning du reranker](#5-fine-tuning-du-reranker)
6. [Agent RAG](#6-agent-rag)
7. [Workflow LangGraph et approbation humaine](#7-workflow-langgraph-et-approbation-humaine)
8. [Serveur MCP de maintenance](#8-serveur-mcp-de-maintenance)
9. [Sécurité](#9-sécurité)
10. [Déploiement](#10-déploiement)
11. [Évaluation](#11-évaluation)
12. [Paramètres de référence](#12-paramètres-de-référence)

---

## 1. Architecture

```
Interface Streamlit (8501)        Bot Telegram
            \                        /
             └──── API FastAPI (8000) ────┘   clé X-API-Key → utilisateur + rôle, limite, contrôle des fichiers
                          │
                Workflow LangGraph (app/workflow.py)
              garde-fou → analyse → branche → (pause humaine)
                 │                                   │
        Agent RAG (app/agent.py)            Client MCP (app/mcp_client.py)
        6 outils LangChain                          │ stdio / JSON-RPC
                 │                          Serveur MCP (mcp_server/server.py)
   Recherche hybride (app/recherche_hybride.py)     │
   BGE-M3 + BM25 → RRF → reranker           Base SQLite de la GMAO de démonstration
                 │                           (data/maintenance.db)
     Qdrant (6333) · Ollama (11434, sur l'hôte)
```

| Couche | Fichiers | Rôle |
|---|---|---|
| Clients | `streamlit_app.py`, `bot/telegram_bot.py`, `bot/service.py`, `app/client.py` | affichage ; aucune logique métier |
| API | `api.py` | authentification, rôles, limites, routes REST |
| Orchestration | `app/workflow.py` | graphe d'états LangGraph, pause `interrupt` |
| Documentation | `app/agent.py`, `app/rag.py`, `app/recherche_hybride.py`, `app/indexing.py` | agent RAG multimodal |
| Maintenance | `mcp_server/`, `app/mcp_client.py` | historique, tickets, création après approbation |
| Sécurité | `app/garde_fous.py`, `app/autorisations.py`, `app/limites.py`, `app/journaux.py`, `mcp_server/securite.py` | voir section 9 |

Toutes les demandes passent par l'API, donc les contrôles de sécurité sont appliqués au même endroit
pour l'interface web et pour le bot.

---

## 2. Modèles utilisés

| Modèle | Type | Rôle | Entraîné par nous |
|---|---|---|---|
| `BAAI/bge-m3` | encodeur Transformer (bi-encodeur), 1024 dimensions | embeddings des passages et des questions | non |
| `clip-ViT-B-32` (sentence-transformers) | encodeur image + texte, 512 dimensions | recherche par photo | non |
| `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | cross-encodeur multilingue | reranker | **oui (fine-tuning complet)** |
| `qwen3.5:4b` (Ollama) | LLM décodeur, quantifié | réponses de l'agent, brouillons de ticket | non |
| `qwen2.5vl:3b` (Ollama) | modèle vision-langage | description des figures | non |
| `Qwen/Qwen2.5-1.5B-Instruct` | LLM | génération des questions d'entraînement (Colab uniquement) | non |

Les digests des modèles Ollama et la version des prompts sont fixés dans `app/versions.py` et renvoyés par `GET /sante`.

---

## 3. Indexation des documents

Chaîne : **PDF → extraction → morceaux + métadonnées → embeddings → Qdrant**
(`scripts/index_pdf.py`, `app/extraction.py`, `app/describe.py`, `app/indexing.py`, `scripts/index_clip.py`).

### Extraction (`app/extraction.py`)

| Type de morceau | Méthode | Détails |
|---|---|---|
| `texte` | `pymupdf4llm.LlamaMarkdownReader` + `SentenceSplitter` (LlamaIndex) | 512 tokens, chevauchement 50 ; morceaux de moins de 30 caractères ignorés |
| `tableau` | `page.find_tables()` (PyMuPDF) → Markdown | légende « Table … » cherchée à moins de 120 points |
| `image` | extraction des images (PyMuPDF) → PNG dans `data/images/<pdf>/` | images de moins de 60 px ignorées ; légende « Figure … » ; position gauche/droite si la légende est partagée |

Métadonnées de chaque morceau : `type`, `page`, `source` (nom du PDF) et, pour les images, `caption`, `image_path`, `image_name`, `position`.
Seuls `type` et `page` entrent dans le calcul du vecteur (`excluded_embed_metadata_keys`).

### Description des images (`app/describe.py`)

Chaque image est envoyée à **Qwen2.5-VL 3b** avec sa légende ; la description produite devient le texte du morceau `image`.
Les descriptions sont mises en cache (`cached_description`) : 1 à 3 minutes par image sur CPU.

### Stockage (Qdrant v1.20.2)

| Collection | Vecteurs | Contenu |
|---|---|---|
| `maintidoc_chunks` | BGE-M3, 1024 dimensions, cosinus | textes, tableaux, descriptions d'images |
| `maintidoc_images_clip` | CLIP, 512 dimensions, cosinus | figures (vecteur calculé à partir de l'image) |

Un PDF réindexé remplace sa version précédente (suppression filtrée sur `source`), ce qui évite les doublons.

### Contenu indexé (corpus de démonstration)

Le corpus compte 30 documents sur 2 familles d'équipements : les groupes de pompage (pompes, moteurs, variateurs,
clapets, vanne, transformateur, automate) et l'air comprimé avec la protection anti-bélier (compresseurs CA1 et CA2,
réservoir RAB1). Générés par `scripts/generer_documents.py` (01 à 10) et `scripts/generer_documents_complement.py` (11 à 30).

| Élément | Nombre |
|---|---|
| PDF | 30 |
| Passages de texte | 32 |
| Tableaux | 40 |
| Images décrites | 21 |
| **Morceaux dans `chunks`** | **93** |
| Vecteurs CLIP | 21 |

---

## 4. Recherche hybride et reranker

Fonction `rechercher()` de `app/recherche_hybride.py`, utilisée par tous les outils de recherche de l'agent.

| Étape | Méthode | Paramètres |
|---|---|---|
| 1. Recherche dense | BGE-M3 dans Qdrant, filtres `type` / `source` | 12 candidats (`RERANKER_CANDIDATS`) |
| 2. Recherche lexicale | BM25 codé dans le projet, sur tous les passages de Qdrant | 12 candidats ; k1 = 1,5 ; b = 0,75 ; minuscules sans accents ; codes techniques gardés (`a05`, `hm-160`) ; index relu toutes les 120 s |
| 3. Fusion | Reciprocal Rank Fusion | k = 60 |
| 4. Reclassement | reranker fine-tuné (`models/reranker_maintidoc`) | textes coupés à 320 tokens |
| 5. Sortie | les `top_k` premiers | 3 passages (texte), 2 (tableaux, images) |

Score RRF d'un passage p :

```
score(p) = Σ sur les listes  1 / (60 + rang(p))
```

La fusion porte sur les rangs, car les scores de BGE-M3 (cosinus) et de BM25 (non bornés) ne sont pas comparables.

Si le dossier du modèle est absent, ou si `RERANKER=0`, la recherche continue avec la fusion RRF seule.

---

## 5. Fine-tuning du reranker

Notebook : [`notebooks/Etape_2_IA_multimodale_et_fine_tuning.ipynb`](../notebooks/Etape_2_IA_multimodale_et_fine_tuning.ipynb), exécuté sur Google Colab (GPU Tesla T4).
Résultats : [`evaluation/finetuning/resultats_finetuning.json`](../evaluation/finetuning/resultats_finetuning.json) et `comparaison_reranker.png`.

### Méthode

**Fine-tuning complet (full fine-tuning), supervisé** : tous les poids du cross-encodeur sont ajustés.
Tâche de **classification binaire pointwise** : pour une paire (question, passage), le modèle prédit 1 si le passage répond à la question, 0 sinon.
Ni LoRA, ni QLoRA, ni distillation : le modèle est petit et l'entraînement complet ne prend que 43 secondes.

### Données

| Étape | Méthode | Nombre |
|---|---|---|
| Documents | les 30 PDF du dépôt | 30 |
| Passages | découpage par blocs PyMuPDF, environ 350 caractères, 60 caractères minimum | 92 |
| Questions | générées par Qwen2.5-1.5B-Instruct (8 par passage demandées, dernière en anglais, décodage glouton), puis filtrées | 735 |
| Paires positives | (question, passage d'origine), étiquette 1 | 735 |
| Négatifs difficiles | 3 passages proches selon BGE-M3, pris d'une autre page, étiquette 0 | 2 205 |
| Négatifs aléatoires | 1 passage au hasard d'une autre page, étiquette 0 | 735 |
| **Total** | | **3 675 paires** |
| Entraînement | 90 % des questions | 3 310 paires |
| Validation | 10 % des questions | 365 paires |
| Test | questions écrites à la main (`evaluation/questions.json`), jamais vues à l'entraînement | 59 questions |

La séparation entraînement / validation se fait **par question** : toutes les paires d'une même question sont du même côté.

### Hyperparamètres

| Paramètre | Valeur |
|---|---|
| Modèle de départ | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` |
| Époques | 2 |
| Taux d'apprentissage | 2e-5 |
| Taille de lot | 16 |
| Longueur maximale | 320 tokens |
| Perte | entropie croisée binaire (`binary_cross_entropy_with_logits`) |
| Optimiseur | AdamW, weight decay 0,01 |
| Planning du taux | échauffement linéaire sur 10 % des étapes, puis décroissance linéaire jusqu'à 0 |
| Écrêtage du gradient | norme 1,0 |
| Précision | mixte float16 (`torch.autocast`, `GradScaler`) |
| Graine | 42 |
| Durée d'entraînement | 43 s (GPU Tesla T4) |

### Courbe de perte (validation)

| Époque | Perte d'entraînement | Perte de validation |
|---|---|---|
| 0 (avant) | — | 0,627 |
| 1 | 0,356 | 0,259 |
| 2 | 0,240 | 0,260 |

La perte de validation est divisée par 2,4 dès la 1re époque, puis se stabilise : pas de surapprentissage marqué.

### Résultats sur les 59 questions de test (20 candidats BGE-M3 reclassés)

| Configuration | nDCG@5 | MRR@10 | Hit@1 | Hit@4 |
|---|---|---|---|---|
| BGE-M3 seul | 0,634 | 0,838 | 74,6 % | 93,2 % |
| BGE-M3 + reranker de base | 0,639 | 0,908 | 83,1 % | 100 % |
| BGE-M3 + reranker fine-tuné | **0,670** | **0,953** | **91,5 %** | **100 %** |

Le fine-tuning apporte +8,5 points de Hit@1 par rapport au reranker de base, et +16,9 points par rapport à BGE-M3 seul.

Pertinence : un passage est pertinent s'il vient du bon document et de la bonne page.

---

## 6. Agent RAG

`app/agent.py` — `create_agent` (LangChain) avec `ChatOllama(qwen3.5:4b, temperature=0, num_ctx=8192)`, réflexion (thinking) désactivée.

| Outil | Retour |
|---|---|
| `chercher_texte(requete)` | 3 passages de texte (recherche hybride) |
| `chercher_tableaux(requete)` | 2 tableaux |
| `chercher_images(requete)` | 2 figures par leur description + 1 par CLIP |
| `chercher_par_photo()` | figures proches de la photo jointe (CLIP), à moins de 5 points de la meilleure |
| `lire_page(page)` | tous les morceaux d'une page |
| `inventaire_document()` | liste des tableaux et figures |

| Gestion du contexte | Valeur |
|---|---|
| Historique de conversation | 3 derniers échanges |
| Budget d'extraits par question | 7 000 caractères |
| Longueur maximale d'un extrait | 1 200 caractères |
| Appels d'outils maximum | 6 (`recursion_limit = 13`) |
| Secours | RAG simple (`app/rag.py`) si aucun outil n'est utilisé ou en cas d'erreur |

Les extraits sont numérotés `[1]`, `[2]`… ; la réponse se termine par `Sources : [n]`, ce qui permet d'afficher les sources et les images citées.
Les extraits des documents non autorisés pour le rôle sont retirés, et les instructions cachées dans les documents sont neutralisées.

---

## 7. Workflow LangGraph et approbation humaine

`app/workflow.py` — `StateGraph(Etat)` compilé avec le checkpointer `InMemorySaver`.

```mermaid
flowchart TD
    START --> analyser
    analyser -->|injection| bloquer --> FIN
    analyser -->|documentation| documentation --> FIN
    analyser -->|pas d'équipement| clarifier --> FIN
    analyser -->|historique ou ticket| consulter_maintenance
    consulter_maintenance -->|historique| repondre_historique --> FIN
    consulter_maintenance -->|accès refusé| FIN
    consulter_maintenance -->|ticket| preparer_brouillon
    preparer_brouillon --> validation_humaine
    validation_humaine -->|approuvé| creer_ticket --> FIN
    validation_humaine -->|refusé| annuler --> FIN
```

- **Analyse** : intention (`documentation`, `historique`, `ticket`) et repère d'équipement détectés par expressions régulières.
- **Brouillon** : Qwen avec sortie structurée Pydantic (`BrouillonTicket` : `titre`, `description`, `priorite` ∈ {basse, moyenne, haute}) via `with_structured_output(method="json_schema")` ; second essai en JSON puis brouillon de secours. Les tickets ouverts proches (similarité de Jaccard des mots ≥ 0,25) sont signalés comme doublons possibles.
- **Pause** : `interrupt()` dans `validation_humaine` ; l'API renvoie `statut = "approbation_requise"` et le `thread_id`.
- **Reprise** : `POST /assistant/approbation` → `GRAPHE.invoke(Command(resume={...}), thread_id)`. Seul l'auteur du workflow peut approuver (403 sinon) ; un brouillon déjà traité renvoie 409.
- Point d'entrée : `workflow.lancer(...)`, appelé par `POST /assistant` dans `api.py`.

---

## 8. Serveur MCP de maintenance

`mcp_server/server.py` (FastMCP, `mcp==1.30.0`), transport **stdio**, lancé par le client `app/mcp_client.py` pour chaque appel.

| Outil | Droit requis | Effet |
|---|---|---|
| `get_equipment_history(equipment_id)` | `lire_historique` | 10 dernières interventions |
| `get_open_tickets(equipment_id)` | `lire_tickets` | tickets ouverts |
| `create_ticket(equipment_id, title, description, approval_token)` | `creer_ticket` | création du ticket |

| Rôle | Droits |
|---|---|
| `technicien` | `lire_historique`, `lire_tickets`, `creer_ticket`, `gerer_documents` |
| `consultant` | `lire_historique`, `lire_tickets` |

- **Identité** : la clé de l'utilisateur est transmise dans la variable d'environnement `MAINTIDOC_USER_KEY` ; le serveur l'authentifie et vérifie le droit à chaque appel. Le modèle de langage ne voit jamais la clé.
- **Jeton d'approbation** (`mcp_server/securite.py`) : HMAC-SHA256 avec `MAINTIDOC_APPROVAL_SECRET` sur `utilisateur | équipement | titre | description | id du brouillon | expiration`. Validité 15 minutes ; comparaison par `hmac.compare_digest`.
- **Idempotence** : l'id du brouillon est la clé ; un second appel renvoie le ticket existant (`deja_cree: true`).
- **Journal** : chaque appel, accepté ou refusé, est écrit dans la base.
- **Équipements** : P1–P3 (pompes HM-160), M1–M3 (moteurs), VF1–VF3 (variateurs VF-45), C1–C3 (clapets), V10 (vanne), TR1 (transformateur), API (automate).

---

## 9. Sécurité

| Risque | Protection | Fichier |
|---|---|---|
| Accès sans compte | `X-API-Key` obligatoire, sauf `/sante` et `/fichiers` (401) | `api.py` |
| Action non autorisée | droits par rôle vérifiés par le serveur MCP (403) | `mcp_server/` |
| Document confidentiel | `09_rapport_incident_cavitation_P2.pdf` réservé au rôle technicien | `app/autorisations.py` |
| Injection de prompt directe | détection par motifs (FR / EN), blocage avant tout appel au modèle, journalisation | `app/garde_fous.py` |
| Injection indirecte (documents) | `neutraliser()` + consigne « données non fiables » dans le prompt | `app/garde_fous.py` |
| Abus | 10 requêtes par minute par utilisateur, fenêtre glissante (429) | `app/limites.py` |
| Fichiers piégés | vérification des premiers octets (JPEG, PNG, PDF), photo ≤ 10 Mo, PDF ≤ 50 Mo, nom choisi par l'API | `app/limites.py`, `api.py` |
| Chemin piégé | `/fichiers` limité au dossier `data/` | `api.py` |
| Fuite de secrets | masquage des clés et jetons dans les journaux | `app/journaux.py` |
| Ticket sans accord | `interrupt` + jeton signé + idempotence | `app/workflow.py`, `mcp_server/securite.py` |
| Bot Telegram | message de connexion supprimé, clé gardée en mémoire, 5 échecs → blocage 10 min | `bot/service.py` |

---

## 10. Déploiement

`Dockerfile` (python:3.13-slim, torch 2.15.0 CPU, utilisateur non root) et `docker-compose.yml` :

| Service | Image | Port (127.0.0.1) | Profil |
|---|---|---|---|
| `qdrant` | `qdrant/qdrant:v1.20.2` | 6333 | par défaut |
| `api` | `maintidoc:1.0` (construite ici) | 8000 | `app` |
| `interface` | `maintidoc:1.0` | 8501 | `app` |
| `bot` | `maintidoc:1.0` | — | `app` |
| `ollama` (optionnel) | `ollama/ollama:0.40.21` | 11434 | `ollama` |

- Ollama tourne normalement sur l'hôte, joint par `host.docker.internal:11434`.
- `.env` lu par `env_file`, jamais copié dans l'image (`.dockerignore`).
- Volumes : `./data`, `./.hf_cache`, `./models`.
- Healthcheck sur `GET /sante` ; `restart: unless-stopped`.
- Versions figées : `requirements.txt` et `constraints.txt`.

```bash
docker compose --profile app up -d --build   # toute l'application
docker compose --profile app ps              # état des services
```

---

## 11. Évaluation

| Évaluation | Commande | Résultat |
|---|---|---|
| Tests automatiques | `pytest` | 98 tests réussis |
| Scénarios complets (application déployée, avec réponses de l'agent et tickets) | `python -m evaluation.scenarios` | 158 / 161 réussis (91 min sur CPU) |
| Scénarios rapides (sans LLM) sur les 30 documents | `python -m evaluation.scenarios --rapide` | 122 / 124 réussis (9 min) |

| Indicateur (application, 30 documents) | Valeur |
|---|---|
| Hit@4 / Hit@1 / MRR de la recherche (hybride + reranker fine-tuné) | 97 % / 88 % / 0,92 |
| Bon type de source | 97 % |
| Historique MCP, clarification, contrôle d'accès, limite de requêtes | 100 % |
| Attaques par injection bloquées | 100 % (0 faux positif) |

| Indicateur (évaluation complète) | Valeur |
|---|---|
| Réponses exactes | 95 % |
| Bon document cité | 100 % |
| Latence médiane d'une réponse (CPU, sans GPU) | 237 s |

Les 2 échecs de l'évaluation rapide sont les questions de recherche Q14 (volume de la bâche d'aspiration) et Q49
(signification de l'alarme A05) : ces informations apparaissent dans plusieurs documents, et la page attendue n'est pas
dans les 4 premiers résultats.

Rapport détaillé : [`evaluation/rapport_scenarios.md`](../evaluation/rapport_scenarios.md).

---

## 12. Paramètres de référence

| Variable (`.env`) | Défaut | Rôle |
|---|---|---|
| `QDRANT_URL` | `http://localhost:6333` | adresse de Qdrant |
| `EMBED_MODEL` | `BAAI/bge-m3` | modèle d'embeddings |
| `CLIP_MODEL` | `clip-ViT-B-32` | modèle CLIP |
| `LLM_MODEL` | `qwen3.5:4b` | LLM de l'agent |
| `VISION_MODEL` | `qwen2.5vl:3b` | modèle de vision |
| `OLLAMA_HOST` | `http://localhost:11434` | adresse d'Ollama |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | 512 / 50 | découpage du texte |
| `RERANKER` | 1 | active le reranker |
| `RERANKER_CANDIDATS` | 12 | candidats relus par le reranker |
| `RERANKER_PATH` | `models/reranker_maintidoc` | dossier du modèle fine-tuné |
| `MAINTIDOC_LIMITE_MINUTE` | 10 | requêtes par minute et par utilisateur |
| `MAINTIDOC_APPROVAL_SECRET` | à définir | secret des jetons d'approbation |
| `TELEGRAM_BOT_TOKEN` | à définir | jeton du bot Telegram |
