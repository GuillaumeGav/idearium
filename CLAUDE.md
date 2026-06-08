# Project Context: Idearium

## 1. Vision and Project Objective
Idearium is a backend-only automation project. It acts as a smart Telegram Bot designed to capture, classify, and organize raw ideas sent by the user, and format them directly for Obsidian (Markdown-based second brain).
The goal is a zero-frontend, high-efficiency MVP built on top of Telegram and Python.

## 2. Technical Stack
- **Architecture:** Backend-only (Telegram acts as the UI)
- **Language:** Python, async (PEP 8 strict)
- **Telegram:** `python-telegram-bot`
- **AI/LLM:** Google Gemini API (`google-generativeai`)
- **Storage:** Markdown `.md` files structured for Obsidian
- **Version Control:** Git via SSH

## 3. Project Structure (Target)
idearium/
├── main.py
├── src/
│   ├── bot/
│   │   └── handlers.py      # Telegram event handlers
│   ├── ai/
│   │   └── classifier.py    # Gemini classification logic
│   └── obsidian/
│       └── writer.py        # Markdown file writing
├── .env
├── .gitignore
└── requirements.txt

## 4. Development Guidelines & Principles
- **Simplicity (80/20):** Lean architecture, readable, easy to debug
- **Security:** Never hardcode secrets. All keys in `.env`. `.env` and vault path in `.gitignore`
- **Modularity:** Handlers / AI logic / File writing strictly separated
- **Error handling:** Catch API timeouts, invalid messages, filesystem errors

## 5. Configuration
TELEGRAM_BOT_TOKEN=your_token
GEMINI_API_KEY=your_key
OBSIDIAN_VAULT_PATH=/path/to/vault/  # À configurer

## 6. Current Status
- Git repo initialized and linked to remote via SSH
- CLAUDE.md created
- Next: set up virtual environment and project structure

## 7. Next Task
- [ ] Install dependencies inside `.venv` (already activated):
      `pip install python-telegram-bot google-generativeai python-dotenv`
- [ ] Freeze dependencies: `pip freeze > requirements.txt`
- [ ] Create `main.py` with a working `/start` command
