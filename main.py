import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from src.ai.classifier import DEFAULT_MODEL, FALLBACK_MODEL, IdeaClassifier
from src.ai.ollama_classifier import DEFAULT_OLLAMA_HOST, OllamaClassifier
from src.ai.claude_classifier import DEFAULT_CLAUDE_MODEL, FALLBACK_CLAUDE_MODEL, ClaudeClassifier
from src.ai.transcriber import DEFAULT_WHISPER_MODEL, LocalTranscriber
from src.bot.handlers import (
    DEFAULT_GROUP_SECONDS,
    handle_text,
    handle_voice,
    on_error,
    save_pending_on_stop,
    start,
)

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# httpx logs full request URLs at INFO level, and Telegram URLs contain the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("google_genai").setLevel(logging.WARNING)
logging.getLogger("faster_whisper").setLevel(logging.WARNING)


async def _preload_whisper(application: Application) -> None:
    """Start loading Whisper right away, so the first voice message is not slow."""
    transcriber: LocalTranscriber = application.bot_data["transcriber"]
    application.bot_data["preload_task"] = asyncio.create_task(transcriber.preload())


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN is not set in .env")

    allowed_id = os.getenv("ALLOWED_USER_ID", "")
    if not allowed_id.isdigit():
        raise ValueError("ALLOWED_USER_ID must be a numeric Telegram user id in .env")

    provider = os.getenv("AI_PROVIDER", "ollama").strip().lower()
    if provider == "ollama":
        ollama_model = os.getenv("OLLAMA_MODEL", "").strip()
        if not ollama_model:
            raise ValueError("OLLAMA_MODEL is not set in .env (see `ollama list`)")
        classifier = OllamaClassifier(
            model=ollama_model, host=os.getenv("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
        )
        logger.info("Classification with Ollama (%s)", ollama_model)
    elif provider == "gemini":
        gemini_key = os.getenv("GEMINI_API_KEY")
        if not gemini_key:
            raise ValueError("GEMINI_API_KEY is not set in .env")
        classifier = IdeaClassifier(
            api_key=gemini_key,
            model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL),
            fallback_model=os.getenv("GEMINI_FALLBACK_MODEL", FALLBACK_MODEL),
        )
        logger.info("Classification with Gemini")
    elif provider == "claude":
        claude_key = os.getenv("ANTHROPIC_API_KEY")
        if not claude_key:
            raise ValueError("ANTHROPIC_API_KEY is not set in .env")
        classifier = ClaudeClassifier(
            api_key=claude_key,
            model=os.getenv("CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL),
            fallback_model=os.getenv("CLAUDE_FALLBACK_MODEL", FALLBACK_CLAUDE_MODEL),
        )
        logger.info("Classification with Claude")
    else:
        raise ValueError("AI_PROVIDER in .env must be 'ollama', 'gemini' or 'claude'")

    vault = os.getenv("OBSIDIAN_VAULT_PATH", "")
    if not vault or not Path(vault).expanduser().is_dir():
        raise ValueError("OBSIDIAN_VAULT_PATH in .env must be an existing folder")

    # Only this user can talk to the bot; everyone else is ignored silently.
    allowed_only = filters.User(user_id=int(allowed_id))

    try:
        group_seconds = float(os.getenv("MESSAGE_GROUP_SECONDS", DEFAULT_GROUP_SECONDS))
    except ValueError as exc:
        raise ValueError("MESSAGE_GROUP_SECONDS in .env must be a number of seconds") from exc

    app = (
        Application.builder()
        .token(token)
        .post_init(_preload_whisper)
        .post_stop(save_pending_on_stop)
        .build()
    )
    app.bot_data["group_seconds"] = group_seconds
    app.bot_data["transcriber"] = LocalTranscriber(
        model_size=os.getenv("WHISPER_MODEL", DEFAULT_WHISPER_MODEL)
    )
    app.bot_data["vault_path"] = Path(vault).expanduser()
    app.bot_data["classifier"] = classifier
    app.add_handler(CommandHandler("start", start, filters=allowed_only))
    app.add_handler(
        MessageHandler(allowed_only & filters.TEXT & ~filters.COMMAND, handle_text)
    )
    app.add_handler(MessageHandler(allowed_only & filters.VOICE, handle_voice))
    app.add_error_handler(on_error)

    logger.info("Bot started. Polling...")
    app.run_polling()


if __name__ == "__main__":
    main()
