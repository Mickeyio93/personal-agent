"""Telegram-bot. Reageert alleen op de gebruikers-ID's in TELEGRAM_ALLOWED_USER_IDS."""

from __future__ import annotations

import datetime as dt
import logging
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from .agent import Agent
from .config import Config
from .dashboard import add_dashboard_routes
from .health import WebServer, add_health_routes, new_web_app
from .memory import Memory
from .review import weekly_review

log = logging.getLogger(__name__)

TELEGRAM_LIMIT = 4096

HELP = """\
Hoi Mike! Ik ben je persoonlijke agent, met een team van coaches:
trainer, voeding, mentaal, business en doelen 2027.

Stuur gewoon een bericht. Handige commando's:
/doelen – je doelen bekijken
/review – de weekreview nu maken
/vergeet – de chatgeschiedenis wissen (het geheugen blijft)
/id – je Telegram-gebruikers-ID tonen
"""


def _chunks(text: str, size: int = TELEGRAM_LIMIT) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)] or [""]


async def _send(update_or_bot, chat_id: int, text: str) -> None:
    for part in _chunks(text):
        await update_or_bot.send_message(chat_id=chat_id, text=part)


def build_application(config: Config, memory: Memory, agent: Agent) -> Application:
    web_server = None
    if config.health_secret or config.dashboard_password:
        web_app = new_web_app()
        if config.health_secret:
            add_health_routes(web_app, memory, config.health_secret)
        if config.dashboard_password:
            add_dashboard_routes(web_app, memory, config.dashboard_password, config.timezone)
        web_server = WebServer(web_app, config.health_host, config.health_port)

    async def post_init(application: Application) -> None:
        if not config.health_secret:
            log.info("Health-ontvangstpunt staat uit (geen HEALTH_WEBHOOK_SECRET).")
        if not config.dashboard_password:
            log.info("Dashboard staat uit (geen DASHBOARD_PASSWORD).")
        if web_server:
            await web_server.start()

    async def post_shutdown(application: Application) -> None:
        if web_server:
            await web_server.stop()

    app = (
        Application.builder()
        .token(config.telegram_token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    allowed = filters.User(user_id=list(config.allowed_user_ids))

    async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        # Werkt voor iedereen, zodat je je eigen ID kunt opvragen bij de eerste installatie.
        await update.message.reply_text(f"Je Telegram-gebruikers-ID is {update.effective_user.id}")

    async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.message.reply_text(HELP)

    async def cmd_goals(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        goals = memory.list_goals()
        if not goals:
            await update.message.reply_text("Er staan nog geen doelen in.")
            return
        lines = [
            f"{g['id']}. ({g['area']}) {g['title']} – {g['target'] or '-'}"
            + (f"\n   voortgang: {g['progress']}" if g["progress"] else "")
            for g in goals
        ]
        await update.message.reply_text("Je doelen:\n" + "\n".join(lines))

    async def cmd_forget(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        memory.clear_history(update.effective_chat.id)
        await update.message.reply_text("Chatgeschiedenis gewist. Je profiel, doelen en notities blijven bewaard.")

    async def cmd_review(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        text = await weekly_review(agent)
        await _send(context.bot, update.effective_chat.id, text)

    async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = update.effective_chat.id
        text = update.message.text
        await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
        history = memory.history(chat_id)
        try:
            answer = await agent.run(text, history)
        except Exception:
            log.exception("Agent faalde")
            answer = "Er ging iets mis bij het verwerken van je bericht. Probeer het zo nog eens."
        else:
            memory.add_message(chat_id, "user", text)
            memory.add_message(chat_id, "assistant", answer)
        await _send(context.bot, chat_id, answer)

    async def on_stranger(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        log.warning("Bericht van niet-toegestane gebruiker genegeerd: id=%s", user.id if user else "?")

    async def scheduled_review(context: ContextTypes.DEFAULT_TYPE) -> None:
        text = await weekly_review(agent)
        for user_id in config.allowed_user_ids:
            await _send(context.bot, user_id, text)

    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("start", cmd_start, filters=allowed))
    app.add_handler(CommandHandler("help", cmd_start, filters=allowed))
    app.add_handler(CommandHandler("doelen", cmd_goals, filters=allowed))
    app.add_handler(CommandHandler("vergeet", cmd_forget, filters=allowed))
    app.add_handler(CommandHandler("review", cmd_review, filters=allowed))
    app.add_handler(MessageHandler(allowed & filters.TEXT & ~filters.COMMAND, on_message))
    app.add_handler(MessageHandler(~allowed, on_stranger))

    review_time = dt.time(config.review_hour, config.review_minute, tzinfo=ZoneInfo(config.timezone))
    # PTB telt dagen als 0 = zondag ... 6 = zaterdag; onze config gebruikt 0 = maandag ... 6 = zondag.
    ptb_day = (config.review_weekday + 1) % 7
    app.job_queue.run_daily(scheduled_review, time=review_time, days=(ptb_day,), name="weekreview")
    return app
