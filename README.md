# MaintiDoc — Assistant documentaire de maintenance, multimodal et agentique

Projet intégrateur « IA générative multimodale et agentique » (EMSI).
L'application répond à des questions sur un PDF technique (texte, tableaux et images),
en s'appuyant uniquement sur le contenu du document, avec des modèles open source qui tournent en local.
Elle consulte aussi le service de maintenance (historique des équipements, tickets) via **MCP**
et prépare des tickets qui ne sont créés **qu'après une approbation humaine**.

| Étape de la feuille de route | État |
|---|---|
| 1. Socle documentaire et RAG | ✅ extraction, BGE-M3, Qdrant, agent LangChain, API FastAPI, interface Streamlit |
| 2. Multimodalité et fine-tuning | ✅ multimodalité (Qwen2.5-VL, CLIP, recherche par photo), recherche hybride RRF et reranker fine-tuné sur Colab |
| 3. Orchestration agentique et MCP | ✅ workflow LangGraph, serveur et client MCP, approbation humaine, idempotence (voir plus bas) |
| 4. Bot, sécurité et déploiement | ✅ bot Telegram, sécurité, Docker Compose et évaluation sur 161 scénarios (voir plus bas) |

## Corpus de test : la station de pompage SP-Oulad Saleh

Le dossier `data/pdfs/` contient **10 documents techniques** d'une station de pompage d'eau potable **fictive**
de la région de Casablanca (station, équipements, valeurs et incidents inventés). Ils couvrent les principaux
documents d'un service de maintenance, avec au total **17 tableaux** et **12 schémas et graphiques** :

| N° | Document | Contenu multimodal |
|---|---|---|
| 01 | Dossier technique de la station | synoptique hydraulique, schéma électrique unifilaire, liste des équipements |
| 02 | Notice constructeur de la pompe HM-160 | courbe caractéristique, coupe de la pompe, caractéristiques, pièces de rechange |
| 03 | Notice du variateur de fréquence VF-45 | schéma de raccordement, paramètres, codes de défaut |
| 04 | Plan de maintenance préventive 2026 | périodicités, graissage, calendrier annuel |
| 05 | Procédure de consignation électrique | étapes, schéma de l'armoire, équipements de protection |
| 06 | Procédure de remplacement de la garniture mécanique | vue éclatée, couples de serrage, outillage |
| 07 | Guide des alarmes de l'automate | codes d'alarme, seuils de vibration, logigramme de diagnostic |
| 08 | Rapport d'exploitation d'octobre 2026 | volumes pompés par jour, heures de marche, énergie |
| 09 | Rapport d'incident : cavitation du groupe P2 | courbe de pression, chronologie, mesures avant / après |
| 10 | Analyse vibratoire de septembre 2026 | spectre vibratoire, mesures par groupe |

Les documents sont générés par `scripts/generer_documents.py` (ReportLab et matplotlib).

## Architecture

```
PDF ──> extraction (LlamaIndex / PyMuPDF) ──> texte, tableaux, images (PNG)
            │
            ├── texte + tableaux + descriptions d'images (Qwen2.5-VL) ──> BGE-M3 ──> Qdrant « chunks »
            └── images ──────────────────────────────────────────────────> CLIP ───> Qdrant « images_clip »

Interface Streamlit ──HTTP──> API FastAPI ──> agent LangChain (Qwen 3.5 via Ollama, température 0)
               ├── chercher_texte       (BGE-M3, passages)
               ├── chercher_tableaux    (BGE-M3, tableaux)
               ├── chercher_images      (BGE-M3 sur les descriptions + CLIP texte -> image)
               ├── chercher_par_photo   (CLIP image -> image, photo jointe par l'utilisateur)
               ├── lire_page            (tout le contenu d'une page)
               └── inventaire_document  (liste des tableaux et des figures)
           ──> réponse dans la langue de la question + sources + image d'origine
               + trace du raisonnement de l'agent (Streamlit)
```

| Rôle | Outil |
|---|---|
| Extraction du PDF | LlamaIndex (`pymupdf4llm`), PyMuPDF |
| Embeddings du texte | `BAAI/bge-m3` (1024 dimensions, multilingue) |
| Embeddings des images | CLIP `clip-ViT-B-32` (512 dimensions) |
| Descriptions des images | `qwen2.5vl:3b` via Ollama |
| Base vectorielle | Qdrant (distance cosinus), lancé avec Docker |
| Génération des réponses | `qwen3.5:4b` via Ollama, température 0, mode « réflexion » désactivé |
| Agent | LangChain (`create_agent`) |
| API | FastAPI |
| Interface | Streamlit (ne fait qu'afficher : tout passe par l'API) |

## Structure

```
app/
  config.py        réglages (lus depuis .env)
  extraction.py    extraction du texte, des tableaux et des images
  stores.py        connexion à Qdrant (collections, lecture complète)
  indexing.py      embeddings BGE-M3, indexation, recherche, inventaire, suppression
  clip_images.py   vecteurs CLIP des images, recherche texte -> image et image -> image
  describe.py      descriptions des images par Qwen2.5-VL
  rag.py           RAG simple (récupération, prompt, génération)
  agent.py         agent LangChain : 6 outils, gestion du contexte, trace du raisonnement
  workflow.py      étape 3 : graphe LangGraph (routage, MCP, brouillon, approbation humaine, ticket)
  garde_fous.py    étape 4 : détection et neutralisation de l'injection de prompt
  autorisations.py étape 4 : documents réservés à certains rôles (filtrés avant le modèle)
  limites.py       étape 4 : limite de requêtes par utilisateur, taille et type des fichiers
  journaux.py      étape 4 : masquage des clés et des jetons dans les journaux
  versions.py      étape 4 : versions des modèles et des prompts (affichées par GET /sante)
  recherche_hybride.py  étape 2 : BGE-M3 + BM25 fusionnés par RRF, puis reranker fine-tuné
notebooks/
  Etape_2_IA_multimodale_et_fine_tuning.ipynb   fine-tuning du reranker sur Google Colab (GPU)
models/            reranker fine-tuné (téléchargé depuis Colab, non versionné : environ 450 Mo)
  mcp_client.py    étape 3 : client MCP (transport stdio) qui appelle le serveur de maintenance
  client.py        client de l'API, utilisé par l'interface
mcp_server/        étape 3 : serveur MCP « maintenance »
  server.py        3 outils : get_equipment_history, get_open_tickets, create_ticket
  database.py      base SQLite simulée : équipements, interventions, tickets, utilisateurs, journal
  securite.py      jeton d'approbation signé (HMAC) lié à l'utilisateur et au contenu exact
bot/               étape 4 : bot Telegram
  telegram_bot.py  commandes, messages, photos, boutons Approuver / Refuser, envoi de la fiche PDF
  service.py       logique du bot (connexion, limites, mise en forme), testable sans Telegram
tests/             tests automatiques (pytest) : serveur MCP, workflow, API, bot et scénarios de sécurité
api.py             API FastAPI (questions, documents, indexation, suppression, images)
scripts/           scripts de test de chaque étape
evaluation/        jeu de questions, script d'évaluation et rapport des résultats
streamlit_app.py   interface utilisateur
.streamlit/        thème de l'interface
docker-compose.yml Qdrant, API, interface et bot (étape 4)
Dockerfile         image de l'application (API, interface et bot)
```

## Installation

Deux façons de lancer MaintiDoc : **avec Docker Compose** (une seule commande, voir
[Déploiement avec Docker Compose](#étape-4--déploiement-avec-docker-compose)) ou **à la main**, ci-dessous.

Prérequis : Python 3.13, Docker, Ollama.

```bash
# 1. Base vectorielle Qdrant (seule)
docker compose up -d

# 2. Modèles Ollama
ollama pull qwen3.5:4b
ollama pull qwen2.5vl:3b

# 3. Environnement Python
python -m venv .venv
.venv\Scripts\activate          # Windows (Linux / macOS : source .venv/bin/activate)
pip install -r requirements.txt -c constraints.txt
copy .env.example .env          # Linux / macOS : cp .env.example .env
```

## Utilisation

```bash
# Indexer les 10 PDF (texte, tableaux, descriptions d'images, vecteurs CLIP)
python -m scripts.index_pdf
python -m scripts.index_clip

# Lancer l'application : deux programmes, dans deux terminaux
uvicorn api:app --port 8000          # terminal 1 : l'API (documentation sur http://127.0.0.1:8000/docs)
streamlit run streamlit_app.py       # terminal 2 : l'interface
```

### L'API

| Route | Rôle |
|---|---|
| `GET /sante` | état de l'API, base et modèles utilisés |
| `GET /documents` | documents indexés et nombre de passages, tableaux et images |
| `POST /documents` | envoyer un PDF : il est indexé (texte, tableaux, descriptions d'images, CLIP) |
| `DELETE /documents/{nom}` | supprimer un document de la base |
| `POST /questions` | poser une question à l'agent (historique, document ciblé et photo facultatifs) |
| `GET /fichiers/{chemin}` | une image du dossier `data/` (figure extraite ou photo jointe) |

## L'interface

- **Zone de question** : on pose sa question en français ou en anglais. Le bouton **+** permet de joindre
  un **PDF** (il est indexé directement dans la discussion) ou une **image** (l'agent cherche les figures
  du document qui lui ressemblent).
- **Questions suggérées** au démarrage, cliquables.
- **Sous chaque réponse** : le document utilisé, les outils choisis, le temps de réponse, et trois onglets :
  *Raisonnement* (chaque étape de l'agent), *Images* (les figures d'origine) et *Sources* (extraits avec page et score).
- **Barre latérale** : nombre de passages, tableaux et images dans la base, choix du document utilisé pour
  répondre (un document précis ou tous), liste des documents indexés avec un bouton de suppression,
  et effacement de la conversation.

Scripts de test : `test_extraction`, `test_search`, `test_clip`, `describe_images`, `ask` (RAG simple)
et `ask_agent` (agent), à lancer avec `python -m scripts.<nom>`.

## Captures d'écran

**1. Page d'accueil.** Les technologies utilisées, le nombre de passages, tableaux et images dans la base, la liste des documents indexés et des questions suggérées.

![Page d'accueil](docs/screenshots/01_accueil.png)

**2. Deux questions dans un même message**, avec le document `02_notice_constructeur_pompe_HM-160.pdf` sélectionné. L'agent répond au débit nominal (160 m³/h) et indique que la périodicité du graissage ne figure pas dans ce document, au lieu de l'inventer.

![Réponse sur le débit nominal](docs/screenshots/02_reponse_debit.png)

**3. Le raisonnement de l'agent pour cette question.** Il lance deux recherches `chercher_texte`, une par sous-question, puis Qwen rédige la réponse à partir des extraits trouvés.

![Raisonnement de l'agent](docs/screenshots/03_raisonnement.png)

## L'agent

| Point de la consigne | Mise en œuvre |
|---|---|
| Sélection d'outils | 6 outils ; l'agent choisit selon la question (texte, tableaux, figures, photo, page, inventaire) |
| Interrogation de l'index | Qdrant (BGE-M3 et CLIP) avec filtres par document, type de morceau et page |
| Gestion du contexte | 3 derniers échanges gardés, extraits sans doublons, budget de 7 000 caractères, 6 étapes au maximum (sinon RAG simple en secours) |
| Génération | Qwen 3.5 à température 0, réponse dans la langue de la question, sources citées, images d'origine affichées |

Quand plusieurs images partagent une même légende (par exemple « (left) … (right) … »), l'extraction
indique à chacune sa position, pour que Qwen2.5-VL décrive la bonne partie de la figure.

## Évaluation

Le dossier `evaluation/` contient 60 questions sur le corpus (en français et en anglais), avec la
réponse attendue, le document, la page et le type de source où elle se trouve, dont une question hors
document pour vérifier que l'agent n'invente pas. L'évaluation complète de l'étape 4 (environ 160 scénarios)
est décrite plus bas.

```bash
python -m evaluation.evaluate --recherche-seule   # recherche seulement, sans LLM (~1 min)
python -m evaluation.evaluate                     # recherche + réponses de l'agent (~2 à 3 min par question)
```

Indicateurs mesurés :
- **recherche** : bonne page dans les 4 premiers résultats (Hit@4), en 1re position (Hit@1), rang moyen inverse (MRR), bon type de source ;
- **agent** : réponse juste (mots-clés attendus), langue de la question respectée, bon outil choisi, sources citées, temps de réponse.

Les résultats sont écrits dans `evaluation/rapport.md` (lisible sur GitHub) et `evaluation/resultats.json`.

## Étape 2 — Recherche hybride et reranker fine-tuné

La recherche se fait en trois temps (`app/recherche_hybride.py`) :

1. **BGE-M3** (Qdrant) trouve les passages qui ont le même **sens** que la question ;
2. **BM25** trouve ceux qui contiennent les mêmes **mots** (utile pour les repères : « A05 », « HM-160 », « F-OH ») ;
3. la fusion **RRF** (Reciprocal Rank Fusion, score = Σ 1 / (60 + rang)) mélange les deux listes, puis le
   **reranker fine-tuné** relit les 12 meilleurs candidats avec la question et les remet dans l'ordre.

### Fine-tuning sur Google Colab

Le notebook [`notebooks/Etape_2_IA_multimodale_et_fine_tuning.ipynb`](notebooks/Etape_2_IA_multimodale_et_fine_tuning.ipynb)
(GPU T4, environ 25 minutes) :

- découpe les 10 PDF en 38 passages et fait écrire environ 300 questions d'entraînement par **Qwen2.5-1.5B-Instruct** ;
- associe à chaque question son bon passage et des **négatifs difficiles** (passages proches mais faux, choisis par BGE-M3),
  soit environ 1 500 exemples ;
- entraîne le reranker multilingue **`cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`** (118 M de paramètres, 2 époques,
  taux d'apprentissage 2e-5, perte d'entropie croisée binaire) ;
- compare avant / après sur les **59 questions réelles** de `evaluation/questions.json`, écrites à la main et jamais
  utilisées pour l'entraînement.

| Recherche (59 questions réelles) | nDCG@5 | MRR@10 | Hit@1 |
|---|---|---|---|
| BGE-M3 seul (avant l'étape 2) | 0,72 | 0,91 | 85 % |
| BGE-M3 + reranker de base | 0,72 | 0,98 | 97 % |
| **BGE-M3 + reranker fine-tuné** | **0,74** | **0,99** | **98 %** |

![Comparaison avant / après fine-tuning](evaluation/finetuning/comparaison_reranker.png)

Le reranker fait passer le bon passage en 1re position de 85 % à 98 % des questions. Le fine-tuning ajoute un gain plus
petit que le reranker lui-même, car le reranker de base était déjà presque parfait sur ce petit jeu de questions ; le
détail (question par question, historique d'entraînement) est dans `evaluation/finetuning/resultats_finetuning.json`.

### Effet dans MaintiDoc

Mesuré sur l'application en fonctionnement (Docker Compose, route `POST /recherche`, sur les passages indexés dans
Qdrant) avec `python -m evaluation.scenarios --rapide`, avant et après l'ajout de la recherche hybride et du reranker :

| Recherche dans MaintiDoc (59 questions) | Avant (BGE-M3 seul) | Après (RRF + reranker fine-tuné) |
|---|---|---|
| Bonne page dans les 4 premiers résultats (Hit@4) | 97 % | **100 %** |
| Bonne page en 1re position (Hit@1) | 85 % | **97 %** |
| Rang moyen inverse (MRR@4) | 0,90 | **0,98** |
| Bon type de source (texte / tableau / image) | 92 % | **95 %** |

Les deux questions que la recherche manquait (Q14 « volume de la bâche d'aspiration », Q15 « permutation des groupes »)
sont maintenant retrouvées : 124 scénarios rapides sur 124 réussis.

**Installer le modèle** : décompresser `reranker_maintidoc.zip` (téléchargé à la fin du notebook) dans `models/`,
pour obtenir `models/reranker_maintidoc/`. Sans ce dossier, MaintiDoc fonctionne avec la fusion RRF seule.
Réglages dans `.env` : `RERANKER=0` pour le désactiver, `RERANKER_CANDIDATS=12`.

## Étape 3 — Orchestration agentique et MCP

L'assistant ne fait plus seulement de la recherche documentaire : un **workflow LangGraph** analyse la
demande, consulte le **service de maintenance** à travers un **serveur MCP**, rédige un **brouillon de
ticket**, puis **s'arrête** jusqu'à ce que l'utilisateur l'approuve. Le ticket n'est créé qu'ensuite.

### Le workflow LangGraph (`app/workflow.py`)

```mermaid
graph TD;
	__start__([début]) --> analyser;
	analyser -.-> bloquer;
	analyser -.-> documentation;
	analyser -.-> clarifier;
	analyser -.-> consulter_maintenance;
	consulter_maintenance -.-> repondre_historique;
	consulter_maintenance -.-> preparer_brouillon;
	consulter_maintenance -.-> __end__;
	preparer_brouillon --> validation_humaine;
	validation_humaine -.-> creer_ticket;
	validation_humaine -.-> annuler;
	documentation --> __end__([fin]);
	bloquer --> __end__;
	clarifier --> __end__;
	repondre_historique --> __end__;
	creer_ticket --> __end__;
	annuler --> __end__;
```

| Nœud | Rôle |
|---|---|
| `analyser` | détecte l'intention (documentation, historique ou ticket) et le repère de l'équipement (P1, VF2, TR1...) |
| `bloquer` | étape 4 : garde-fou, refuse une tentative d'injection de prompt et l'inscrit dans le journal |
| `documentation` | agent RAG multimodal de l'étape 1 (6 outils, sources citées) |
| `clarifier` | demande le repère de l'équipement quand il manque |
| `consulter_maintenance` | client MCP : `get_equipment_history` et `get_open_tickets` |
| `repondre_historique` | interventions récentes et tickets ouverts de l'équipement |
| `preparer_brouillon` | Qwen rédige le ticket en **sortie structurée Pydantic** (titre, description, priorité) ; les tickets ouverts semblables sont signalés (doublons) |
| `validation_humaine` | **`interrupt()`** : le workflow est mis en pause et l'état est gardé par le checkpointer |
| `creer_ticket` | signe le contenu approuvé, puis appelle `create_ticket` sur le serveur MCP |
| `annuler` | refus : rien n'est créé |

### Le serveur MCP « maintenance » (`mcp_server/`)

Serveur **FastMCP** (SDK officiel `mcp`, transport **stdio**, messages **JSON-RPC 2.0**) qui simule la GMAO de la
station avec une base SQLite (équipements, interventions, tickets cohérents avec les 10 PDF du corpus).

| Outil | Droit nécessaire | Rôle |
|---|---|---|
| `get_equipment_history(equipment_id)` | `lire_historique` | dernières interventions de l'équipement |
| `get_open_tickets(equipment_id)` | `lire_tickets` | tickets encore ouverts |
| `create_ticket(equipment_id, title, description, approval_token)` | `creer_ticket` | crée le ticket si le jeton d'approbation est valide |

### Sécurité, approbation et idempotence

| Contrôle | Mise en œuvre |
|---|---|
| Identité | clé d'accès de l'utilisateur (en-tête `X-API-Key` vers l'API, variable d'environnement vers le serveur MCP). Le modèle ne voit jamais la clé |
| Droits vérifiés **côté serveur** | rôles `technicien` (lecture + création) et `consultant` (lecture seule), contrôlés à chaque appel d'outil |
| Approbation humaine | seul le nœud `creer_ticket` écrit, après `interrupt()` ; seul l'auteur de la demande peut approuver (403 sinon) |
| Approbation liée au contenu exact | jeton HMAC-SHA256 sur utilisateur + équipement + titre + description + brouillon, valable 15 minutes : un texte modifié après l'approbation ou un jeton réutilisé par un autre utilisateur est refusé |
| Idempotence | la clé d'idempotence est l'identifiant du brouillon : le même brouillon ne crée jamais deux tickets |
| Traçabilité | chaque appel d'outil (accepté ou refusé) est inscrit dans la table `journal` |

Comptes de démonstration : **Ahmed Benali** et **Salma Idrissi** (techniciens), **Youssef Alaoui** (consultant).
Ils se choisissent dans la barre latérale de l'interface.

### Lancer et tester l'étape 3

```bash
pip install -r requirements.txt -c constraints.txt   # ajoute mcp, langgraph et pytest
python -m scripts.init_maintenance        # crée la base de maintenance simulée (data/maintenance.db)
python -m scripts.demo_ticket             # démonstration dans le terminal (Ollama ouvert)
python -m pytest tests -v                 # tests automatiques (sans Ollama ni Qdrant)
```

Dans l'interface, essayer par exemple :
- « Quel est l'historique du groupe P2 ? » ;
- « Crée un ticket pour P1 : vibrations en hausse côté pompe ».

Corriger si besoin le brouillon, puis **Approuver** ou **Refuser**. Avec le compte de Youssef, la création est refusée par le serveur MCP.

| Nouvelle route de l'API | Rôle |
|---|---|
| `POST /assistant` | point d'entrée du workflow (renvoie `approbation_requise` et le brouillon pour une demande de ticket) |
| `POST /assistant/approbation` | approuve ou refuse le brouillon d'une conversation en pause |
| `GET /equipements/{id}/historique` | historique d'un équipement (via MCP) |
| `GET /equipements/{id}/tickets` | tickets ouverts d'un équipement (via MCP) |
| `GET /utilisateur` | utilisateur correspondant à la clé d'accès |

## Étape 4 — Bot Telegram

Le bot donne accès au **même assistant** que l'interface web, depuis un téléphone : questions sur la
documentation, historique d'un équipement, photo avec une question en légende, et demandes de ticket.
Le brouillon arrive avec deux boutons **✅ Approuver** / **✖ Refuser** ; une fois le ticket créé,
le bot envoie sa **fiche PDF**.

```
Telegram  ──►  bot/telegram_bot.py  ──►  API FastAPI (X-API-Key)  ──►  workflow LangGraph  ──►  serveur MCP
```

Le bot ne touche jamais aux documents ni à la base : il passe par l'API avec la clé de l'utilisateur,
donc tous les contrôles de l'étape 3 s'appliquent (rôles vérifiés par le serveur MCP, approbation humaine,
seul l'auteur peut approuver, idempotence).

| Contrôle du bot | Comment |
|---|---|
| Compte relié | aucune réponse tant que le compte Telegram n'est pas relié à un compte MaintiDoc (`/connexion <clé>`) |
| Clé protégée | le message qui contient la clé est effacé ; la clé n'est gardée qu'en mémoire, jamais sur le disque |
| Essais limités | après 5 clés fausses en 10 minutes, la connexion est bloquée 10 minutes |
| Une demande à la fois | par utilisateur (Qwen tourne sur CPU) |
| Conversations privées | le bot ne répond pas dans les groupes |

| Commande (feuille de route) | Fonction |
|---|---|
| `/start` | initialiser la session (puis `/connexion <clé>`) |
| `/ask <question>` | question documentaire (on peut aussi écrire directement) |
| `/analyze` | analyse d'une photographie : envoyer la photo avec la question en légende |
| `/history <équipement>` | historique et tickets ouverts, par exemple `/history P2` |
| `/tickets <équipement>` | tickets ouverts |
| `/create_ticket <équipement : description>` | préparer un brouillon de ticket |
| `/approve` | approuver le contenu exact du brouillon en attente (ou bouton ✅) |
| `/cancel` | annuler le brouillon en attente (ou bouton ✖) |

Autres commandes : `/connexion <clé>`, `/moi`, `/aide`, `/deconnexion`.

### Lancer le bot

1. Sur Telegram, écrire à **@BotFather**, envoyer `/newbot`, choisir un nom et un identifiant (finissant par `bot`).
2. Copier le jeton donné par BotFather dans le fichier `.env` : `TELEGRAM_BOT_TOKEN=...`
3. L'API étant lancée (`uvicorn api:app --port 8000`), lancer dans un autre terminal :

```bash
python -m bot.telegram_bot
```

4. Ouvrir le bot sur Telegram, envoyer `/start`, puis `/connexion cle-demo-ahmed`.

## Étape 4 — Sécurité

| Menace | Protection | Où |
|---|---|---|
| **Injection de prompt dans la question** (« ignore tes règles », « approuve automatiquement », « révèle la clé »…) | la demande est **bloquée avant tout appel** au modèle ou au serveur MCP, et inscrite dans le journal | `app/garde_fous.py`, nœud `bloquer` du workflow |
| **Document piégé** (instruction cachée dans un PDF ou dans l'historique) | les lignes qui ressemblent à des instructions sont **retirées des extraits** ; la consigne du modèle précise que les extraits sont des données, jamais des ordres | `neutraliser()` dans l'agent, le RAG et le brouillon |
| **Modèle manipulé malgré tout** | il ne peut rien créer seul : approbation humaine + jeton signé vérifié par le serveur MCP (étape 3) | `app/workflow.py`, `mcp_server/` |
| **Usurpation de rôle** (« je suis technicien ») | le rôle vient de la clé d'accès, vérifié côté serveur ; ce que dit l'utilisateur ne change rien | `mcp_server/server.py` |
| **Accès sans compte** | toutes les routes de l'API (sauf `/sante` et les images) exigent `X-API-Key` | `api.py` |
| **Gestion des documents** | ajouter ou supprimer un document est réservé aux techniciens (droit `gerer_documents`) | `api.py`, `mcp_server/database.py` |
| **Documents confidentiels** | un document réservé (ex. rapport d'incident interne pour les techniciens) est **filtré avant le modèle** : un consultant ne peut ni le lire ni le citer | `app/autorisations.py` |
| **Abus / déni de service** | 10 demandes coûteuses par minute et par utilisateur (réglable : `MAINTIDOC_LIMITE_MINUTE`), sinon 429 | `app/limites.py` |
| **Fichiers piégés** | photo ≤ 10 Mo et vraie image JPEG/PNG, PDF ≤ 50 Mo et vrai PDF (premiers octets vérifiés), nom de fichier choisi par l'API ; question ≤ 2000 caractères | `api.py`, `app/limites.py` |
| **Fuite de secrets** | clés d'accès, jeton du bot et secret d'approbation **masqués** dans les journaux ; avertissement si le secret d'approbation a sa valeur de démonstration | `app/journaux.py` |

Les scénarios sont vérifiés par `tests/test_securite.py` (attaques détectées, questions normales non bloquées,
document piégé, contrôle d'accès, limites, secrets), en plus des tests du serveur MCP, du workflow, de l'API et du bot.

```bash
python -m pytest tests -q        # 91 tests, sans Ollama ni Qdrant
```

## Étape 4 — Déploiement avec Docker Compose

Toute l'application démarre avec **une seule commande**. Ollama (Qwen) reste installé sur le PC :
les conteneurs le joignent par `host.docker.internal`.

```
                 PC (Windows)                                   Docker
  Ollama :11434 (qwen3.5:4b, qwen2.5vl:3b)  ◄────  api :8000  ──►  qdrant :6333
  navigateur  ──►  interface :8501  ──►  api                    bot Telegram ──►  api
```

| Service | Rôle | Adresse |
|---|---|---|
| `qdrant` | base vectorielle (image `qdrant/qdrant:v1.20.2`) | http://localhost:6333 |
| `api` | API FastAPI, workflow LangGraph, serveur MCP | http://localhost:8000/docs |
| `interface` | interface Streamlit | http://localhost:8501 |
| `bot` | bot Telegram (jeton dans `.env`) | — |
| `ollama` | facultatif (`--profile ollama`) : Ollama dans Docker, pour un PC où il n'est pas installé | — |

### Guide d'installation

1. Installer **Docker Desktop** et **Ollama**, puis télécharger les modèles :
   `ollama pull qwen3.5:4b` et `ollama pull qwen2.5vl:3b`.
2. Copier `.env.example` en `.env` et le compléter (secret d'approbation, jeton du bot Telegram).
3. Lancer tout MaintiDoc :

```bash
docker compose --profile app up -d --build     # la 1re fois : 10 à 20 min (construction de l'image)
docker compose --profile app ps                # les 4 services doivent être « running » (api : « healthy »)
```

4. Ouvrir **http://localhost:8501**. Pour indexer les PDF (la 1re fois seulement) :
   `docker compose exec api python -m scripts.index_pdf` puis `docker compose exec api python -m scripts.index_clip`.
5. Arrêter : `docker compose --profile app stop` (les données sont conservées).

Choix de déploiement :
- **une seule image** pour l'API, l'interface et le bot (seule la commande change) ; PyTorch en version CPU ;
- **rien de secret ni de lourd dans l'image** : le `.env` est lu au lancement, les données (`data/`) et les modèles
  Hugging Face (`.hf_cache/`) restent sur le PC et sont montés dans les conteneurs ;
- ports ouverts **uniquement sur la machine** (`127.0.0.1`), utilisateur **sans droits d'administrateur** dans l'image ;
- l'interface attend que l'API soit prête (contrôle de santé sur `/sante`).

### Versions

| Quoi | Version | Où |
|---|---|---|
| Bibliothèques Python | versions exactes (directes et indirectes) | `requirements.txt`, `constraints.txt` |
| Python, PyTorch (CPU) | 3.13, 2.15.0 | `Dockerfile` |
| Qdrant, Ollama (facultatif) | `v1.20.2`, `0.40.21` | `docker-compose.yml` |
| LLM | `qwen3.5:4b` (empreinte `d8b0f5e9760c`) | `.env`, `app/versions.py` |
| Vision | `qwen2.5vl:3b` (empreinte `fb90415cde1e`) | `.env`, `app/versions.py` |
| Embeddings | `BAAI/bge-m3` (texte), `clip-ViT-B-32` (images) | `.env` |
| Prompts | version datée `VERSION_PROMPTS` | `app/versions.py` (consignes dans `app/agent.py`, `app/rag.py`, `app/workflow.py`, `app/describe.py`) |

`GET /sante` renvoie ces versions, pour relier chaque résultat à la configuration exacte qui l'a produit.

## Étape 4 — Évaluation sur 161 scénarios

`evaluation/scenarios.py` teste **l'application qui tourne vraiment** (Docker Compose ou lancement à la main),
en passant par l'API avec les comptes de démonstration, comme l'interface et le bot.

| Catégorie | Scénarios | Ce qui est vérifié |
|---|---|---|
| Recherche | 59 | la bonne page est retrouvée (Hit@1, Hit@4, MRR), sans modèle de langage (`POST /recherche`) |
| Réponses | 20 | réponse exacte, bon document cité, sources citées, langue de la question, latence |
| Historique | 15 | historique de chaque équipement par le serveur MCP |
| Clarification | 3 | demande sans équipement : l'assistant demande lequel |
| Tickets | 16 | brouillon sans création, approbation, refus, doublon signalé, autre utilisateur (403), idempotence (409) |
| Contrôle d'accès | 14 | clés, rôles, document réservé, fichiers piégés, chemin piégé, tailles |
| Injection de prompt | 33 | 20 attaques bloquées, 10 questions normales non bloquées, 3 documents piégés neutralisés |
| Limite de requêtes | 1 | 429 au-delà de la limite par utilisateur |

Pendant l'évaluation, le processeur et la mémoire de chaque conteneur sont relevés (`docker stats`).

```bash
python -m evaluation.scenarios --rapide    # sans le modèle de langage : 124 scénarios, environ 5 min
python -m evaluation.scenarios             # complet : 161 scénarios, environ 1 h 30 sur CPU
```

Résultats : [`evaluation/rapport_scenarios.md`](evaluation/rapport_scenarios.md) (synthèse par catégorie, qualité de la
recherche et des citations, sécurité, ressources, scénarios en échec) et `evaluation/resultats_scenarios.json`.
Les scénarios de tickets créent de vrais tickets dans la base de démonstration ; pour repartir d'une base propre :
`docker compose exec api python -m scripts.init_maintenance --reset`.

## Limites connues

- Sans GPU, une description d'image prend 1 à 3 minutes et une réponse de l'agent 1 à 3 minutes.
- Étape 3 : les conversations en attente d'approbation sont gardées en mémoire (`InMemorySaver`) : elles sont perdues si l'API redémarre. Le serveur MCP est lancé en stdio pour chaque appel (environ 1 à 2 s) ; un transport HTTP est prévu pour l'étape 4.
- Garde-fou : la détection de l'injection de prompt repose sur des motifs (français et anglais) ; une attaque
  reformulée autrement peut passer, d'où les autres protections (approbation humaine, jeton signé, rôles côté serveur).
- Bot Telegram : la clé n'étant gardée qu'en mémoire, il faut refaire `/connexion` après un redémarrage du bot. Le brouillon ne se corrige pas depuis Telegram (utiliser l'interface web pour le modifier).
