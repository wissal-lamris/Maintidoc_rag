"""Logique du bot Telegram, indépendante de Telegram (donc testable sans réseau).

Le bot ne touche jamais directement aux documents ni à la base de maintenance : il passe par l'API
FastAPI, avec la clé d'accès de l'utilisateur. Les contrôles de l'étape 3 s'appliquent donc à l'identique
(rôles vérifiés par le serveur MCP, approbation humaine, seul l'auteur peut approuver, idempotence).

Sécurité côté bot :
  - un compte Telegram n'a accès à rien tant qu'il n'est pas relié à un compte MaintiDoc (/connexion <clé>) ;
  - la clé n'est gardée qu'en mémoire (jamais écrite sur le disque) ; après un redémarrage, on se reconnecte ;
  - après 5 clés fausses en 10 minutes, la connexion est bloquée 10 minutes (contre les essais au hasard) ;
  - une seule demande à la fois par utilisateur (Qwen tourne sur CPU) ; l'API limite aussi le nombre
    de demandes par minute (429) ;
  - un seul brouillon en attente par utilisateur : /approve et /cancel portent sur ce brouillon exact.
"""
import html
import re
import threading
import time
from dataclasses import dataclass, field

from app import client as api_client
from app.client import APIError

MAX_ECHECS = 5            # clés fausses autorisées...
FENETRE_ECHECS = 600      # ... sur 10 minutes, puis blocage pendant cette même durée
HISTORIQUE_MAX = 6        # derniers messages envoyés à l'assistant comme contexte
LIMITE_MESSAGE = 3800     # Telegram refuse les messages de plus de 4096 caractères

ACCUEIL = (
    "🛠️ <b>MaintiDoc</b> : assistant de maintenance de la station SP-Oulad Saleh.\n\n"
    "Je réponds à vos questions sur la documentation technique, je donne l'historique d'un équipement "
    "et je prépare des tickets de maintenance, que vous approuvez avant leur création.\n\n"
    "Pour commencer, reliez votre compte :\n<code>/connexion votre-cle</code>\n\n"
    "/aide pour voir les exemples."
)

AIDE = (
    "<b>Commandes</b>\n"
    "/connexion <code>clé</code> : relier votre compte MaintiDoc\n"
    "/ask <code>question</code> : question sur la documentation\n"
    "/analyze : analyser une photo (envoyez-la avec votre question en légende)\n"
    "/history <code>P2</code> : historique d'un équipement\n"
    "/tickets <code>P2</code> : tickets ouverts d'un équipement\n"
    "/create_ticket <code>P1 : description</code> : préparer un ticket\n"
    "/approve : approuver le brouillon en attente (contenu exact affiché)\n"
    "/cancel : annuler le brouillon en attente\n"
    "/moi : compte connecté · /deconnexion : oublier votre clé\n\n"
    "<b>Vous pouvez aussi écrire directement</b>\n"
    "• Quel est le débit nominal de la pompe HM-160 ?\n"
    "• Quel est l'historique du groupe P2 ?\n"
    "• Crée un ticket pour P1 : vibrations en hausse côté pompe\n\n"
    "📷 Vous pouvez aussi envoyer une <b>photo</b>, avec votre question en légende.\n"
    "⏱ Une réponse peut prendre 1 à 3 minutes (modèles locaux sur CPU)."
)


@dataclass
class Session:
    cle: str
    utilisateur: dict
    historique: list[dict] = field(default_factory=list)
    en_attente: str | None = None     # conversation dont le brouillon attend /approve ou /cancel


@dataclass
class Reponse:
    textes: list[str]                 # messages à envoyer (format HTML de Telegram)
    brouillon: dict | None = None     # brouillon de ticket à approuver
    thread_id: str | None = None      # conversation LangGraph en pause
    ticket_id: str | None = None      # ticket créé : on envoie sa fiche PDF
    erreur: bool = False


# ---------- Mise en forme (Markdown de l'assistant -> HTML de Telegram) ----------
def en_html(texte: str) -> str:
    """Échappe le texte, puis convertit le gras **...**, le code `...` et les puces."""
    t = html.escape(texte, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t, flags=re.S)
    t = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", t)
    t = re.sub(r"(?m)^\s*[-*] ", "• ", t)
    return t


def decouper(texte: str, limite: int = LIMITE_MESSAGE) -> list[str]:
    """Découpe un long texte en morceaux acceptés par Telegram (de préférence entre deux paragraphes)."""
    morceaux, courant = [], ""
    for paragraphe in texte.split("\n\n"):
        while len(paragraphe) > limite:
            if courant:
                morceaux.append(courant)
                courant = ""
            morceaux.append(paragraphe[:limite])
            paragraphe = paragraphe[limite:]
        if courant and len(courant) + 2 + len(paragraphe) > limite:
            morceaux.append(courant)
            courant = paragraphe
        else:
            courant = f"{courant}\n\n{paragraphe}" if courant else paragraphe
    if courant:
        morceaux.append(courant)
    return morceaux or [""]


def pied(r: dict) -> str:
    """Ligne sous la réponse : sources, outils utilisés et durée."""
    lignes = []
    vues, sources = set(), []
    for s in r.get("sources", []):
        cle = (s.get("source", ""), s.get("page"))
        if cle not in vues:
            vues.add(cle)
            sources.append(f"{s.get('source', '?')}" + (f" p. {s['page']}" if s.get("page") else ""))
    if sources:
        lignes.append("📚 " + " · ".join(html.escape(x) for x in sources[:5]))
    outils = list(dict.fromkeys(r.get("tools", [])))
    details = []
    if outils:
        details.append(" → ".join(outils))
    if r.get("secondes") is not None:
        details.append(f"{r['secondes']} s")
    if details:
        lignes.append("<i>" + html.escape(" · ".join(details)) + "</i>")
    return "\n".join(lignes)


def formater(r: dict) -> list[str]:
    textes = [en_html(m) for m in decouper(r.get("answer", "") or "(réponse vide)")]
    p = pied(r)
    if p:
        if len(textes[-1]) + len(p) + 2 <= 4096:
            textes[-1] += "\n\n" + p
        else:
            textes.append(p)
    return textes


def formater_historique(h: dict, t: dict | None = None) -> str:
    """Historique d'un équipement (et ses tickets ouverts) renvoyé par l'API, en HTML de Telegram."""
    e = lambda x: html.escape(str(x), quote=False)  # noqa: E731
    eq = h["equipement"]
    lignes = [f"🔧 <b>{e(eq['id'])}</b> : {e(eq['type'])} {e(eq['modele'])} ({e(eq['description'])})", "",
              "<b>Dernières interventions</b>"]
    lignes += [f"• {e(i['date'])} · <i>{e(i['type'])}</i> : {e(i['description'])}" for i in h["interventions"]] \
        or ["• aucune"]
    if t is not None:
        lignes += ["", formater_tickets(t)]
    return "\n".join(lignes) + "\n\n<i>Source : service de maintenance (serveur MCP)</i>"


def formater_tickets(t: dict) -> str:
    e = lambda x: html.escape(str(x), quote=False)  # noqa: E731
    lignes = [f"<b>Tickets ouverts · {e(t['equipement'])}</b>"]
    lignes += [f"• <b>{e(x['id'])}</b> ({e(x['date_creation'][:10])}) : {e(x['titre'])}" for x in t["tickets"]] \
        or ["• aucun"]
    return "\n".join(lignes)


def carte_brouillon(b: dict) -> str:
    """Texte du brouillon de ticket affiché au-dessus des boutons Approuver / Refuser."""
    e = lambda x: html.escape(str(x), quote=False)  # noqa: E731
    texte = (f"📝 <b>Brouillon de ticket</b> · {e(b['equipement'])} · priorité {e(b.get('priorite', 'moyenne'))}\n\n"
             f"<b>Titre :</b> {e(b['titre'])}\n\n<b>Description :</b>\n{e(b['description'])}")
    if b.get("doublons"):
        texte += ("\n\n⚠️ Ticket(s) déjà ouvert(s) qui ressemblent à cette demande : "
                  + " ; ".join(f"{e(t['id'])} « {e(t['titre'])} »" for t in b["doublons"]))
    return texte + "\n\nVérifiez le brouillon : rien n'est créé sans votre approbation."


# ---------- Le service ----------
class ServiceBot:
    def __init__(self, api=api_client):
        self.api = api
        self.sessions: dict[int, Session] = {}
        self.echecs: dict[int, list[float]] = {}
        self.occupes: set[int] = set()
        self._verrou = threading.Lock()

    # --- connexion ---
    def secondes_de_blocage(self, tid: int) -> int:
        maintenant = time.time()
        essais = [t for t in self.echecs.get(tid, []) if maintenant - t < FENETRE_ECHECS]
        self.echecs[tid] = essais
        if len(essais) < MAX_ECHECS:
            return 0
        return int(FENETRE_ECHECS - (maintenant - essais[-MAX_ECHECS])) + 1

    def connexion(self, tid: int, cle: str) -> str:
        attente = self.secondes_de_blocage(tid)
        if attente:
            return f"⛔ Trop de clés fausses. Réessayez dans {attente // 60 + 1} min."
        cle = (cle or "").strip()
        if not cle:
            return "Indiquez votre clé : <code>/connexion votre-cle</code>"
        try:
            u = self.api.utilisateur(cle)
        except APIError as e:
            if "(401)" in str(e):
                self.echecs.setdefault(tid, []).append(time.time())
                restants = MAX_ECHECS - len(self.echecs[tid])
                return "⛔ Clé inconnue." + (f" Encore {restants} essai(s)." if restants > 0 else "")
            return f"⚠️ {html.escape(str(e))}"
        self.echecs.pop(tid, None)
        self.sessions[tid] = Session(cle=cle, utilisateur=u)
        return (f"✅ Connecté : <b>{html.escape(u['nom'])}</b> ({html.escape(u['role'])}).\n"
                "Votre message contenant la clé a été effacé ; la clé n'est gardée qu'en mémoire.\n\n"
                "Posez votre question, ou /aide.")

    def deconnexion(self, tid: int) -> str:
        return "Déconnecté : votre clé est oubliée." if self.sessions.pop(tid, None) else "Vous n'étiez pas connecté."

    def moi(self, tid: int) -> str:
        s = self.sessions.get(tid)
        if not s:
            return "Non connecté. Utilisez <code>/connexion votre-cle</code>."
        return f"Connecté : <b>{html.escape(s.utilisateur['nom'])}</b> ({html.escape(s.utilisateur['role'])})."

    # --- demandes ---
    def _prendre(self, tid: int) -> Reponse | None:
        """Vérifie que l'utilisateur est connecté et n'a pas déjà une demande en cours."""
        if tid not in self.sessions:
            return Reponse(["🔒 Reliez d'abord votre compte : <code>/connexion votre-cle</code>"], erreur=True)
        with self._verrou:
            if tid in self.occupes:
                return Reponse(["⏳ Votre demande précédente est encore en cours, patientez."], erreur=True)
            self.occupes.add(tid)
        return None

    def _erreur_api(self, tid: int, e: APIError) -> Reponse:
        if "(401)" in str(e):  # clé révoquée entre-temps
            self.sessions.pop(tid, None)
            return Reponse(["🔒 Votre clé n'est plus valide. Reconnectez-vous avec /connexion."], erreur=True)
        return Reponse([f"⚠️ {html.escape(str(e))}"], erreur=True)

    def demander(self, tid: int, question: str, photo: tuple[str, bytes] | None = None) -> Reponse:
        refus = self._prendre(tid)
        if refus:
            return refus
        s = self.sessions[tid]
        try:
            r = self.api.assistant(question, s.historique[-HISTORIQUE_MAX:], s.cle, None, photo)
        except APIError as e:
            return self._erreur_api(tid, e)
        finally:
            self.occupes.discard(tid)
        s.historique = (s.historique + [{"role": "user", "content": question},
                                        {"role": "assistant", "content": r.get("answer", "")}])[-HISTORIQUE_MAX:]
        if r.get("statut") == "approbation_requise":
            s.en_attente = r["thread_id"]  # /approve et /cancel porteront sur ce brouillon
            return Reponse([], brouillon=r["approbation"], thread_id=r["thread_id"])
        return Reponse(formater(r))

    def creer_ticket(self, tid: int, texte: str) -> Reponse:
        """/create_ticket P1 : description  ->  même parcours qu'une demande écrite (brouillon à approuver)."""
        texte = (texte or "").strip()
        if not texte:
            return Reponse(["Précisez l'équipement et le problème : <code>/create_ticket P1 : vibrations en hausse"
                            "</code>"], erreur=True)
        return self.demander(tid, f"Crée un ticket pour {texte}")

    def consulter(self, tid: int, equipement: str, avec_historique: bool = True) -> Reponse:
        """/history et /tickets : lecture directe via l'API et le serveur MCP (sans modèle, donc rapide)."""
        equipement = (equipement or "").strip().upper()
        if not equipement:
            commande = "history" if avec_historique else "tickets"
            return Reponse([f"Précisez l'équipement : <code>/{commande} P2</code>"], erreur=True)
        refus = self._prendre(tid)
        if refus:
            return refus
        cle = self.sessions[tid].cle
        try:
            t = self.api.tickets_ouverts(equipement, cle)
            if not avec_historique:
                return Reponse([formater_tickets(t)])
            return Reponse([formater_historique(self.api.historique(equipement, cle), t)])
        except APIError as e:
            return self._erreur_api(tid, e)
        finally:
            self.occupes.discard(tid)

    def decider_en_attente(self, tid: int, approuve: bool) -> Reponse:
        """/approve et /cancel : décision sur le dernier brouillon proposé à cet utilisateur."""
        s = self.sessions.get(tid)
        if s is None:
            return Reponse(["🔒 Reliez d'abord votre compte : <code>/connexion votre-cle</code>"], erreur=True)
        if not s.en_attente:
            return Reponse(["Aucun brouillon de ticket en attente. Demandez d'abord un ticket, par exemple : "
                            "<code>/create_ticket P1 : vibrations en hausse</code>"], erreur=True)
        return self.decider(tid, s.en_attente, approuve)

    def decider(self, tid: int, thread_id: str, approuve: bool) -> Reponse:
        refus = self._prendre(tid)
        if refus:
            return refus
        s = self.sessions[tid]
        try:
            r = self.api.approuver(thread_id, approuve, s.cle)
        except APIError as e:
            if "(409)" in str(e):  # déjà approuvé ou refusé (par un bouton ou par /approve) : rien à refaire
                if s.en_attente == thread_id:
                    s.en_attente = None
                return Reponse(["ℹ️ Ce brouillon a déjà été traité : rien n'a été refait."])
            return self._erreur_api(tid, e)
        finally:
            self.occupes.discard(tid)
        if s.en_attente == thread_id:
            s.en_attente = None
        return Reponse(formater(r), ticket_id=(r.get("ticket") or {}).get("id"))

    def fiche_pdf(self, tid: int, ticket_id: str) -> bytes:
        return self.api.ticket_pdf(ticket_id, self.sessions[tid].cle)
