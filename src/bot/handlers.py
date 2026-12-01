"""Telegram event handlers for Idearium.

Messages sent in quick succession (text or voice) are grouped into ONE idea:
each new message restarts a short timer, and the idea is saved when the timer ends.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path

from telegram import Message, Update
from telegram.constants import ChatAction
from telegram.error import TelegramError
from telegram.ext import Application, ContextTypes

from src.ai.classifier import Classification, ClassificationError, IdeaClassifier
from src.ai.transcriber import LocalTranscriber, TranscriptionError
from src.obsidian.writer import make_title, save_audio, scan_vault, write_note

logger = logging.getLogger(__name__)

MAX_VOICE_BYTES = 15 * 1024 * 1024
TRANSCRIPTION_PREVIEW_CHARS = 300
FALLBACK_TAG = "a-classer"
DEFAULT_GROUP_SECONDS = 30.0
GEMINI_DOWN = "Gemini n'a pas répondu (serveurs surchargés ou délai dépassé)"


@dataclass
class PendingIdea:
    """Messages waiting to be saved together as one idea."""

    parts: list[str] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)
    last_message: Message | None = None
    timer: asyncio.Task | None = None


def _pending(context: ContextTypes.DEFAULT_TYPE) -> dict[int, PendingIdea]:
    return context.bot_data.setdefault("pending", {})


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reply to /start. Only reachable by the allowed user (filter set in main.py)."""
    if update.message is None or update.effective_user is None:
        return
    logger.info("/start received from user %s", update.effective_user.id)
    await update.message.reply_text("Idearium est en ligne.")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Add a text message to the idea being collected."""
    message = update.message
    if message is None or not message.text:
        return
    logger.info("Text message received (%d characters)", len(message.text))
    _add_part(context, message, message.text, "texte")


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Transcribe a voice message locally, then add the text to the idea being collected."""
    message = update.message
    if message is None or message.voice is None:
        return
    chat_id = message.chat_id
    # Do not save the group while this voice message is being transcribed.
    _stop_timer(context, chat_id)
    try:
        transcription = await _transcribe_voice(message, context)
        if transcription:
            _add_part(context, message, transcription, "vocal")
    finally:
        if chat_id in _pending(context) and _pending(context)[chat_id].timer is None:
            _start_timer(context, chat_id)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log unexpected errors so that the bot stays online."""
    logger.error("Unhandled error", exc_info=context.error)


async def save_pending_on_stop(application: Application) -> None:
    """Bot stopping (Ctrl+C): save the ideas still waiting, raw, so nothing is lost."""
    pending: dict[int, PendingIdea] = application.bot_data.get("pending", {})
    vault_path: Path = application.bot_data["vault_path"]
    for chat_id, idea in list(pending.items()):
        if idea.timer is not None:
            idea.timer.cancel()
        text = _join(idea)
        try:
            path = write_note(
                vault_path, title=make_title(text), original=text,
                source=_source(idea), tags=[FALLBACK_TAG],
            )
            logger.info("Bot stopping: pending idea saved raw (%s)", path.name)
        except OSError:
            logger.exception("Bot stopping: could not save the pending idea")
        pending.pop(chat_id, None)


# --- Grouping ----------------------------------------------------------------


def _add_part(
    context: ContextTypes.DEFAULT_TYPE, message: Message, text: str, source: str
) -> None:
    idea = _pending(context).setdefault(message.chat_id, PendingIdea())
    idea.parts.append(text.strip())
    idea.sources.add(source)
    idea.last_message = message
    _stop_timer(context, message.chat_id)
    _start_timer(context, message.chat_id)


def _stop_timer(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    idea = _pending(context).get(chat_id)
    if idea is not None and idea.timer is not None:
        idea.timer.cancel()
        idea.timer = None


def _start_timer(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    idea = _pending(context)[chat_id]
    idea.timer = asyncio.create_task(_save_when_quiet(context, chat_id, idea))


async def _save_when_quiet(
    context: ContextTypes.DEFAULT_TYPE, chat_id: int, idea: PendingIdea
) -> None:
    seconds = context.bot_data.get("group_seconds", DEFAULT_GROUP_SECONDS)
    await asyncio.sleep(seconds)  # cancelled if another message arrives
    if _pending(context).get(chat_id) is not idea:
        return
    _pending(context).pop(chat_id)
    idea.timer = None
    try:
        await _process_idea(idea, context)
    except Exception:  # keep the bot alive whatever happens
        logger.exception("Could not process the grouped idea")


def _join(idea: PendingIdea) -> str:
    return "\n\n".join(part for part in idea.parts if part)


def _source(idea: PendingIdea) -> str:
    return next(iter(idea.sources)) if len(idea.sources) == 1 else "texte et vocal"


# --- Steps ---------------------------------------------------------------------


async def _typing(message: Message) -> None:
    try:
        await message.chat.send_action(ChatAction.TYPING)
    except TelegramError:
        pass  # purely cosmetic


async def _transcribe_voice(message: Message, context: ContextTypes.DEFAULT_TYPE) -> str:
    """Return the transcription, or "" after saving the raw audio if it failed."""
    voice = message.voice
    logger.info("Voice message received (%s bytes, %s)", voice.file_size, voice.mime_type)
    if voice.file_size and voice.file_size > MAX_VOICE_BYTES:
        await message.reply_text("Ce vocal est trop volumineux (limite 15 Mo). Il n'est pas enregistré.")
        return ""
    try:
        telegram_file = await voice.get_file()
        audio = bytes(await telegram_file.download_as_bytearray())
    except TelegramError:
        logger.exception("Could not download the voice message")
        await message.reply_text(
            "Erreur : impossible de récupérer ton vocal depuis Telegram. Réessaie dans un instant."
        )
        return ""

    vault_path: Path = context.bot_data["vault_path"]
    transcriber: LocalTranscriber = context.bot_data["transcriber"]
    await _typing(message)
    try:
        transcription = await transcriber.transcribe(audio)
    except TranscriptionError:
        logger.exception("Transcription failed, keeping the raw audio")
        await _save_raw_audio(message, vault_path, audio, "La transcription locale a échoué")
        return ""
    if not transcription:
        logger.warning("Empty transcription, keeping the raw audio")
        await _save_raw_audio(
            message, vault_path, audio, "Je n'ai rien compris à ce vocal (silence, bruit ?)"
        )
    return transcription


async def _process_idea(idea: PendingIdea, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = idea.last_message
    text = _join(idea)
    source = _source(idea)
    if message is None or not text:
        return
    vault_path: Path = context.bot_data["vault_path"]
    classifier: IdeaClassifier = context.bot_data["classifier"]
    logger.info("Saving one idea from %d message(s) (%d characters)", len(idea.parts), len(text))

    await _typing(message)
    index = await asyncio.to_thread(scan_vault, vault_path)
    try:
        result = await classifier.classify(
            text, known_notes=index.note_stems, known_tags=index.tags
        )
    except ClassificationError:
        logger.exception("Classification failed, saving the raw idea")
        await _save_raw_text(message, vault_path, text, source, len(idea.parts))
        return

    title = result.title or make_title(text)
    try:
        path = write_note(
            vault_path,
            title=title,
            original=text,
            source=source,
            summary=result.summary,
            tags=result.tags,
            links=result.links,
        )
    except OSError:
        logger.exception("Could not write the note")
        await message.reply_text(
            "Erreur : impossible d'écrire la note dans le vault. Rien n'a été enregistré."
        )
        return

    transcription = text if "vocal" in idea.sources else None
    await message.reply_text(
        _format_confirmation(title, result, path.name, transcription, len(idea.parts))
    )


async def _save_raw_text(
    message: Message, vault_path: Path, text: str, source: str, count: int
) -> None:
    """Gemini could not classify: keep the text (or transcription) as is, tag it to sort later."""
    try:
        path = write_note(
            vault_path, title=make_title(text), original=text, source=source, tags=[FALLBACK_TAG]
        )
    except OSError:
        logger.exception("Could not save the raw idea")
        await message.reply_text(
            f"Erreur : {GEMINI_DOWN.lower()}, et je n'ai pas pu écrire dans le vault. "
            "Rien n'a été enregistré."
        )
        return

    await message.reply_text(
        f"{GEMINI_DOWN} : ton idée{_grouped(count)} est quand même enregistrée telle quelle, "
        f"sans synthèse ni liens (tag #{FALLBACK_TAG}).\nFichier : {path.name}"
    )


async def _save_raw_audio(message: Message, vault_path: Path, audio: bytes, reason: str) -> None:
    """Transcription failed: keep the audio file in the vault and embed it in a note."""
    try:
        audio_path = save_audio(vault_path, audio)
        path = write_note(
            vault_path,
            title="Vocal non transcrit",
            original=f"![[{audio_path.name}]]",
            source="vocal",
            tags=[FALLBACK_TAG],
        )
    except OSError:
        logger.exception("Could not save the raw audio")
        await message.reply_text(
            f"Erreur : {reason.lower()} et je n'ai pas pu écrire dans le vault. "
            "Rien n'a été enregistré."
        )
        return

    await message.reply_text(
        f"{reason} : ton vocal est quand même conservé tel quel (tag #{FALLBACK_TAG}).\n"
        f"Fichier : {path.name}"
    )


def _grouped(count: int) -> str:
    return f" ({count} messages regroupés)" if count > 1 else ""


def _format_confirmation(
    title: str, result: Classification, filename: str, transcription: str | None, count: int
) -> str:
    tags = " ".join(f"#{tag}" for tag in result.tags) or "aucun"
    links = ", ".join(f"[[{link}]]" for link in result.links) or "aucun"
    lines = [
        f"Enregistré ✅{_grouped(count)}",
        f"Titre : {title}",
        f"Tags : {tags}",
        f"Liens : {links}",
        f"Synthèse : {result.summary or '(aucune)'}",
    ]
    if transcription is not None:
        preview = transcription.strip()
        if len(preview) > TRANSCRIPTION_PREVIEW_CHARS:
            preview = preview[:TRANSCRIPTION_PREVIEW_CHARS].rstrip() + "…"
        lines.append(f"Transcription : {preview}")
    lines.append(f"Fichier : {filename}")
    return "\n".join(lines)
