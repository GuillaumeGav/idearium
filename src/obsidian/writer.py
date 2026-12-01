"""Write Idearium notes as Markdown files in an Obsidian vault."""

import logging
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_TITLE = "Idée sans titre"
AUDIO_FOLDER = "_audio"
MAX_FILENAME_LENGTH = 80
MAX_NOTES_SENT = 200
MAX_TAGS_SENT = 100

_FORBIDDEN_CHARS = re.compile(r'[\\/:*?"<>|#^\[\]]')
_DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2} ")
_TAGS_LINE = re.compile(r"^tags:\s*\[(.*)\]\s*$", re.MULTILINE)


@dataclass(frozen=True)
class VaultIndex:
    """What already exists in the vault, used to keep tags and links consistent."""

    note_stems: list[str]
    tags: list[str]


def make_title(text: str, max_words: int = 8) -> str:
    """Build a provisional title from the first words of the text."""
    stripped = text.strip()
    first_line = stripped.splitlines()[0] if stripped else ""
    return " ".join(first_line.split()[:max_words]) or DEFAULT_TITLE


def _safe_filename(title: str) -> str:
    """Remove characters that are forbidden in file names or break Obsidian links."""
    cleaned = _FORBIDDEN_CHARS.sub("", title)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned[:MAX_FILENAME_LENGTH].strip(" .") or DEFAULT_TITLE


def _render_link(stem: str) -> str:
    """Link to a note by file name, displaying the title without its date prefix."""
    label = _DATE_PREFIX.sub("", stem)
    return f"[[{stem}|{label}]]" if label != stem else f"[[{stem}]]"


def _build_content(
    day: str,
    title: str,
    original: str,
    source: str,
    summary: str,
    tags: list[str],
    links: list[str],
) -> str:
    lines = [
        "---",
        f"date: {day}",
        f"source: {source}",
        f"tags: [{', '.join(tags)}]",
        "---",
        f"# {title}",
        "",
    ]
    if summary:
        lines += [f"**Synthèse :** {summary}", ""]
    if links:
        lines += ["**Idées liées :** " + ", ".join(_render_link(link) for link in links), ""]
    original = original.strip()
    separator = "\n\n" if "\n" in original else " "
    lines += ["---", f"**Original :**{separator}{original}", ""]
    return "\n".join(lines)


def write_note(
    vault_path: Path,
    title: str,
    original: str,
    source: str = "texte",
    summary: str = "",
    tags: list[str] | None = None,
    links: list[str] | None = None,
    today: date | None = None,
) -> Path:
    """Write one note and return its path. Never overwrites an existing note.

    Path: "YYYY-MM/YYYY-MM-DD Title.md" (one folder per month); a "(2)", "(3)"...
    suffix is added on collision.
    `links` are note file names (without ".md"). Raises OSError if the write fails.
    """
    day_date = today or date.today()
    day = day_date.isoformat()
    folder = vault_path / f"{day_date:%Y-%m}"
    folder.mkdir(exist_ok=True)
    content = _build_content(day, title, original, source, summary, tags or [], links or [])
    base = f"{day} {_safe_filename(title)}"

    counter = 1
    while True:
        name = base if counter == 1 else f"{base} ({counter})"
        path = folder / f"{name}.md"
        try:
            with path.open("x", encoding="utf-8") as note_file:
                note_file.write(content)
        except FileExistsError:
            counter += 1
            continue
        logger.info("Note written: %s", path.relative_to(vault_path))
        return path


def save_audio(vault_path: Path, data: bytes, extension: str = ".ogg") -> Path:
    """Keep a voice message in the vault (used when it cannot be transcribed).

    Raises OSError if the write fails.
    """
    folder = vault_path / AUDIO_FOLDER
    folder.mkdir(exist_ok=True)
    base = f"{datetime.now():%Y-%m-%d vocal %H%M%S}"

    counter = 1
    while True:
        name = base if counter == 1 else f"{base} ({counter})"
        path = folder / f"{name}{extension}"
        try:
            with path.open("xb") as audio_file:
                audio_file.write(data)
        except FileExistsError:
            counter += 1
            continue
        logger.info("Audio saved: %s", path.name)
        return path


def _list_notes(vault_path: Path) -> list[Path]:
    """All notes of the vault, in every folder, except hidden folders (.obsidian...)."""
    return [
        note
        for note in vault_path.rglob("*.md")
        if not any(part.startswith(".") for part in note.relative_to(vault_path).parts)
    ]


def scan_vault(vault_path: Path) -> VaultIndex:
    """List recent note names and the tags already in use. Never raises."""
    try:
        notes = sorted(_list_notes(vault_path), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        logger.exception("Could not scan the vault")
        return VaultIndex(note_stems=[], tags=[])

    counts: Counter[str] = Counter()
    for note in notes:
        try:
            head = note.read_text(encoding="utf-8")[:2000]
        except (OSError, ValueError):
            continue
        match = _TAGS_LINE.search(head)
        if not match:
            continue
        for raw_tag in match.group(1).split(","):
            tag = raw_tag.strip().strip("#\"'")
            if tag:
                counts[tag] += 1

    return VaultIndex(
        note_stems=[note.stem for note in notes][:MAX_NOTES_SENT],
        tags=[tag for tag, _ in counts.most_common(MAX_TAGS_SENT)],
    )
