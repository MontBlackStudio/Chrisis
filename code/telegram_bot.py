"""Chrisis Telegram bot."""
import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from soul import load_system_prompt
from ollama_client import chat
from memory import append_turn, load_recent_turns
from tools import TOOLS_SCHEMA
from config import (
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_AUTHORIZED_USER_ID,
    OLLAMA_MODEL,
    HISTORY_TURNS,
)

logging.basicConfig(
    format="%(asctime)s [%(name)s] %(levelname)s - %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("chrisis-telegram")

SYSTEM_PROMPT = load_system_prompt()


def is_authorized(update: Update) -> bool:
    if not update.effective_user:
        return False
    return update.effective_user.id == TELEGRAM_AUTHORIZED_USER_ID


async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    await update.message.reply_text(
        f"Hola Chris. Estoy en {OLLAMA_MODEL} local. Escribe lo que necesites."
    )


async def whoami(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    user = update.effective_user
    await update.message.reply_text(
        f"User ID: {user.id}\nUsername: @{user.username}\nModelo: {OLLAMA_MODEL}"
    )


async def handle_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        log.warning(f"No autorizado de {update.effective_user.id}")
        return

    user_text = update.message.text
    log.info(f"[user] {user_text[:80]}")

    previous_turns = load_recent_turns(HISTORY_TURNS)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + previous_turns
    messages.append({"role": "user", "content": user_text})

    append_turn("user", user_text, channel="telegram")

    await ctx.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    try:
        response = chat(messages, stream=False, tools=TOOLS_SCHEMA)
    except Exception as e:
        log.error(f"Ollama error: {e}")
        await update.message.reply_text(f"Error: {e}")
        return

    log.info(f"[chrisis] {response[:80]}")
    append_turn("assistant", response, channel="telegram")

    if len(response) <= 4000:
        await update.message.reply_text(response)
    else:
        for i in range(0, len(response), 4000):
            await update.message.reply_text(response[i:i + 4000])


def main():
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN no esta seteado")
    if TELEGRAM_AUTHORIZED_USER_ID == 0:
        raise RuntimeError("TELEGRAM_AUTHORIZED_USER_ID no esta seteado")

    log.info(f"Bot arrancando. Modelo: {OLLAMA_MODEL}")
    log.info(f"Usuario autorizado: {TELEGRAM_AUTHORIZED_USER_ID}")

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("whoami", whoami))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    log.info("Bot escuchando.")
    app.run_polling()


if __name__ == "__main__":
    main()
