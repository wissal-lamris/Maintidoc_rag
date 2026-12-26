"""Bot Telegram de MaintiDoc.

Lancement (l'API doit tourner : uvicorn api:app --port 8000) :
    python -m bot.telegram_bot

Le jeton du bot (donné par @BotFather) se met dans le fichier .env : TELEGRAM_BOT_TOKEN=...
Le bot fonctionne en « long polling » : il va chercher les messages chez Telegram, aucune adresse
publique n'est nécessaire. Il ne répond qu'en conversation privée.
"""
import asyncio
import contextlib
import logging
import os
import sys

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import TelegramError
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler,
                          filters)

from app import client as api_client
from app.client import APIError
from app.config import API_URL  # charge aussi le fichier .env
from bot.service import ACCUEIL, AIDE, Reponse, ServiceBot, carte_brouillon

logging.basicConfig(format="%(asctime)s  %(levelname)s  %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # sinon une ligne par appel à Telegram
log = logging.getLogger("maintidoc.bot")

SERVICE = ServiceBot()
PRIVE = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE  # conversations privées, messages non modifiés
HTML = ParseMode.HTML


def boutons(thread_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("✅ Approuver", callback_data=f"ok:{thread_id}"),
                                  InlineKeyboardButton("✖ Refuser", callback_data=f"non:{thread_id}")]])


async def ecrit(chat, fin: asyncio.Event) -> None:
    """Affiche « en train d'écrire… » tant que l'assistant travaille (Telegram l'efface après 5 s)."""
    while not fin.is_set():
        with contextlib.suppress(TelegramError):
            await chat.send_action(ChatAction.TYPING)
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(fin.wait(), timeout=4)


async def envoyer(message, r: Reponse) -> None:
    for texte in r.textes:
        await message.reply_text(texte, parse_mode=HTML, disable_web_page_preview=True)
    if r.brouillon:
        await message.reply_text(carte_brouillon(r.brouillon), parse_mode=HTML,
                                 reply_markup=boutons(r.thread_id))


# ---------- Commandes ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(ACCUEIL, parse_mode=HTML)


async def aide(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(AIDE, parse_mode=HTML)


async def connexion(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cle = " ".join(context.args or [])
    if cle:  # on efface le message qui contient la clé, pour qu'elle ne reste pas dans la conversation
        with contextlib.suppress(TelegramError):
            await update.message.delete()
    texte = await asyncio.to_thread(SERVICE.connexion, update.effective_user.id, cle)
    await update.effective_chat.send_message(texte, parse_mode=HTML)


async def moi(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(SERVICE.moi(update.effective_user.id), parse_mode=HTML)


async def deconnexion(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(SERVICE.deconnexion(update.effective_user.id), parse_mode=HTML)


# ---------- Questions (texte ou photo) ----------
async def traiter(update: Update, question: str, photo: tuple[str, bytes] | None = None) -> None:
    tid = update.effective_user.id
    if tid not in SERVICE.sessions:
        await update.message.reply_text("🔒 Reliez d'abord votre compte : <code>/connexion votre-cle</code>",
                                        parse_mode=HTML)
        return
    attente = await update.message.reply_text("⏳ Je cherche… (1 à 3 minutes)")
    fin = asyncio.Event()
    tache = asyncio.create_task(ecrit(update.effective_chat, fin))
    try:
        r = await asyncio.to_thread(SERVICE.demander, tid, question, photo)
    finally:
        fin.set()
        await tache
        with contextlib.suppress(TelegramError):
            await attente.delete()
    await envoyer(update.message, r)


async def texte(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await traiter(update, update.message.text.strip())


async def photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id not in SERVICE.sessions:
        await traiter(update, "")  # renvoie le message « reliez votre compte »
        return
    fichier = await update.message.photo[-1].get_file()  # la plus grande taille
    contenu = bytes(await fichier.download_as_bytearray())
    question = (update.message.caption or "").strip() or "Quelle figure du document ressemble à cette photo ?"
    await traiter(update, question, ("photo_telegram.jpg", contenu))


# ---------- Boutons Approuver / Refuser ----------
async def decision(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    requete = update.callback_query
    action, _, thread_id = (requete.data or "").partition(":")
    approuve = action == "ok"
    tid = update.effective_user.id
    await requete.answer("Création du ticket…" if approuve else "Refus…")
    carte = requete.message.text_html
    await requete.edit_message_text(carte + ("\n\n⏳ Création du ticket par le serveur MCP…" if approuve
                                             else "\n\n⏳ Annulation…"), parse_mode=HTML)
    r = await asyncio.to_thread(SERVICE.decider, tid, thread_id, approuve)
    if r.erreur:  # on remet les boutons pour pouvoir réessayer
        await requete.edit_message_text(carte, parse_mode=HTML, reply_markup=boutons(thread_id))
    else:
        nom = SERVICE.sessions[tid].utilisateur["nom"] if tid in SERVICE.sessions else ""
        await requete.edit_message_text(carte + (f"\n\n✅ Approuvé par {nom}" if approuve else "\n\n✖ Refusé"),
                                        parse_mode=HTML)
    await envoyer(requete.message, r)
    if r.ticket_id:  # fiche PDF du ticket créé
        try:
            pdf = await asyncio.to_thread(SERVICE.fiche_pdf, tid, r.ticket_id)
            await requete.message.reply_document(InputFile(pdf, filename=f"{r.ticket_id}.pdf"),
                                                 caption=f"Fiche du ticket {r.ticket_id}")
        except APIError as e:
            await requete.message.reply_text(f"⚠️ {e}")


async def autre(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Envoyez un message texte ou une photo. /aide pour les exemples.")


async def erreur(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Erreur pendant le traitement d'un message", exc_info=context.error)
    if isinstance(update, Update) and update.effective_chat:
        with contextlib.suppress(TelegramError):
            await update.effective_chat.send_message("⚠️ Une erreur inattendue s'est produite. Réessayez.")


async def au_demarrage(app: Application) -> None:
    await app.bot.set_my_commands([
        BotCommand("connexion", "Relier votre compte MaintiDoc"),
        BotCommand("moi", "Compte connecté"),
        BotCommand("aide", "Exemples de questions"),
        BotCommand("deconnexion", "Oublier votre clé"),
    ])
    moi_bot = await app.bot.get_me()
    log.info("Bot démarré : https://t.me/%s  (Ctrl + C pour arrêter)", moi_bot.username)


def construire(jeton: str) -> Application:
    app = (Application.builder().token(jeton).concurrent_updates(True)
           .post_init(au_demarrage).build())
    app.add_handler(CommandHandler("start", start, filters=PRIVE))
    app.add_handler(CommandHandler("aide", aide, filters=PRIVE))
    app.add_handler(CommandHandler("help", aide, filters=PRIVE))
    app.add_handler(CommandHandler("connexion", connexion, filters=PRIVE))
    app.add_handler(CommandHandler("moi", moi, filters=PRIVE))
    app.add_handler(CommandHandler("deconnexion", deconnexion, filters=PRIVE))
    app.add_handler(MessageHandler(PRIVE & filters.TEXT & ~filters.COMMAND, texte))
    app.add_handler(MessageHandler(PRIVE & filters.PHOTO, photo))
    app.add_handler(CallbackQueryHandler(decision, pattern=r"^(ok|non):"))
    app.add_handler(MessageHandler(PRIVE & ~filters.COMMAND & ~filters.TEXT & ~filters.PHOTO, autre))
    app.add_error_handler(erreur)
    return app


def main() -> None:
    jeton = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not jeton:
        sys.exit("TELEGRAM_BOT_TOKEN manquant : ajoutez dans le fichier .env la ligne\n"
                 "TELEGRAM_BOT_TOKEN=le-jeton-donne-par-BotFather")
    try:
        api_client.sante()
    except APIError:
        log.warning("L'API ne répond pas sur %s : lancez-la avec  uvicorn api:app --port 8000", API_URL)
    construire(jeton).run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
