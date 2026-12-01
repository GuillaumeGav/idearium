"""Temporary diagnostic: which Gemini models answer right now with my key?

Run with the venv active:  python diag_gemini.py
Never prints the API key. Safe to delete afterwards.
"""
import os
import time

from dotenv import load_dotenv
from google import genai

load_dotenv()
key = os.getenv("GEMINI_API_KEY", "")
client = genai.Client(api_key=key)


def short(error: Exception) -> str:
    return " ".join(str(error).replace(key, "***").split())[:160]


try:
    names = [
        m.name.removeprefix("models/")
        for m in client.models.list()
        if "generateContent" in (m.supported_actions or [])
    ]
    print(f"{len(names)} modèles utilisables avec cette clé. Ceux en 'flash' :")
    print("  " + ", ".join(sorted(n for n in names if "flash" in n)))
except Exception as exc:
    print("Liste des modèles impossible :", type(exc).__name__, short(exc))

candidates = [
    os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
]
print("\nAppel minuscule sur chaque modèle :")
for model in dict.fromkeys(candidates):
    start = time.time()
    try:
        reply = client.models.generate_content(model=model, contents="Réponds juste : ok")
        print(f"  OK   {model:28s} {time.time() - start:4.1f}s  {reply.text.strip()[:20]!r}")
    except Exception as exc:
        print(f"  ÉCHEC {model:27s} {time.time() - start:4.1f}s  {type(exc).__name__}: {short(exc)}")
