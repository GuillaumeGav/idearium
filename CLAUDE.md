# Project Context: Idearium

## 1. Vision and Project Objective
Idearium is a backend-only automation project. It acts as a smart Telegram Bot designed to capture, classify, and organize raw ideas sent by the user, and format them directly for Obsidian (Markdown-based second brain).
The goal is a zero-frontend, high-efficiency MVP built on top of Telegram and Python.

## 2. Technical Stack
- **Architecture:** Backend-only (Telegram acts as the UI)
- **Language:** Python, async (PEP 8 strict)
- **Telegram:** `python-telegram-bot`
- **Voice transcription:** local Whisper via `faster-whisper` (model `medium`, override with `WHISPER_MODEL`); no API
- **AI/LLM:** Google Gemini API via the `google-genai` SDK (NOT the old `google-generativeai`), model `gemini-3.8-flash` (override with `GEMINI_MODEL` in `.env`)
- **Storage:** Markdown `.md` files structured for Obsidian
- **Version Control:** Git via SSH

## 3. Project Structure (Target)
idearium/
├── main.py
├── src/
│   ├── bot/
│   │   └── handlers.py      # Telegram handlers: /start, text, voice, errors
│   ├── ai/
│   │   ├── classifier.py    # Gemini: title, summary, tags, links
│   │   └── transcriber.py   # Local Whisper: voice -> text
│   └── obsidian/
│       └── writer.py        # Notes, audio fallback, vault scan
├── .env
├── .gitignore
└── requirements.txt

## 4. Development Guidelines & Principles
- **Simplicity (80/20):** Lean architecture, readable, easy to debug
- **Security:** Never hardcode secrets. All keys in `.env`. `.env` and vault path in `.gitignore`
- **Modularity:** Handlers / AI logic / File writing strictly separated
- **Error handling:** Catch API timeouts, invalid messages, filesystem errors
- **Language:** Code, comments and this file in English. Generated notes in French.

## 5. Product Specification (MVP)
**Input:** text messages or Telegram voice messages (.ogg), in French.
**Flow:**
1. Telegram message received (`handlers.py`)
2. Messages sent less than `MESSAGE_GROUP_SECONDS` (default 30) apart are grouped into one idea; voice is transcribed locally by Whisper (`transcriber.py`)
3. Gemini summarizes, tags and links the idea (`classifier.py`)
4. One Markdown note per idea is written to the Obsidian vault (`writer.py`)
5. Bot replies in Telegram with a detailed confirmation: "Enregistré", the title, the tags, the proposed [[links]] and the summary saved

**Classification strategy (goal: a useful Obsidian graph):**
- Free tags, but consistent: pass the list of existing tags to Gemini so it reuses them and only creates a new one when necessary.
- Links: pass existing note titles to Gemini so it proposes 2-3 relevant `[[links]]` to related notes.
- Out of MVP (later): embeddings for similarity search.

**Note format** (path: `YYYY-MM/YYYY-MM-DD Title.md`, one folder per month, written in French):
```markdown
---
date: YYYY-MM-DD
source: vocal | texte | texte et vocal
tags: [tag1, tag2]
---
# Title

**Synthèse :** 2-3 sentences that keep the meaning of the original idea.

**Idées liées :** [[Other note]], [[Another note]]

---
**Original :** raw text or transcription
```

**Security:** the bot only answers to the Telegram user id in `ALLOWED_USER_ID`. Messages from anyone else are ignored silently.

## 6. Configuration (.env)
TELEGRAM_BOT_TOKEN=your_token
ALLOWED_USER_ID=your_telegram_id
GEMINI_API_KEY=your_key
OBSIDIAN_VAULT_PATH=/path/to/idearium-vault   # local test folder for now; change later (iCloud/Dropbox)

## 7. Current Status
- Bot runs; `/start` works, everything filtered on `ALLOWED_USER_ID`
- Messages (text and voice) are buffered per chat; each new message restarts the timer; the group is saved as ONE note when the timer ends. On Ctrl+C, pending ideas are saved raw (`a-classer`)
- Voice: transcribed locally by Whisper (Gemini audio failed repeatedly with 503/timeouts). Model preloaded at startup, downloaded once from Hugging Face
- Text / transcription: classified by Gemini (title, summary, tags, links); existing tags and note names are sent for consistency; invented links filtered out
- Gemini retries 3x per model with backoff, then falls back to `gemini-3.6-flash`
- Every note keeps the summary AND the untouched original (raw text or transcription)
- Notes are stored in monthly folders `YYYY-MM/`; the vault scan is recursive (hidden folders ignored)
- Tested offline with fakes (9 checks); real Whisper NOT yet tested on the Mac

## 8. Working Mode (rules for the AI)
- Work one task at a time and stop after it. Do not anticipate next steps.
- Wait for explicit validation before moving on.
- Never create files that were not asked for.
- Use the already-activated `.venv`; never install packages globally.

## 9. Next Tasks (in order)
- [x] `/start` handler + filter on `ALLOWED_USER_ID`
- [x] Bot created with BotFather, `.env` filled
- [x] Text message -> note in the test vault
- [x] Gemini call: summary, tags, links
- [x] Voice messages
- [x] Group messages sent in quick succession into one idea
- [x] Local transcription with Whisper
- [x] Monthly folders
- [ ] Real-world test on the Mac (Whisper + grouping); tune the prompt in `src/ai/classifier.py`
- [ ] Re-process notes tagged `a-classer`
- [ ] RAG: find ideas again from Telegram (embeddings, possibly local with Ollama)
- [ ] Move the vault to iCloud/Dropbox
