"""Idea classification (title, summary, tags, links) with a local Ollama model."""

import asyncio
import json
import logging
from typing import Any

import httpx

from src.ai.classifier import (
    CLASSIFY_PROMPT,
    RESPONSE_SCHEMA,
    Classification,
    ClassificationError,
    parse_response,
)

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
# Loading the model into memory the first time can take a while.
REQUEST_TIMEOUT_SECONDS = 300
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 5.0
KEEP_ALIVE = "15m"  # keep the model in memory between grouped messages


class OllamaClassifier:
    """Same interface as the Gemini classifier, but runs on this computer."""

    def __init__(
        self,
        model: str,
        host: str = DEFAULT_OLLAMA_HOST,
        client: httpx.AsyncClient | None = None,
        retry_delay: float = RETRY_DELAY_SECONDS,
    ) -> None:
        self._model = model
        self._url = host.rstrip("/") + "/api/chat"
        self._client = client or httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS)
        self._retry_delay = retry_delay

    async def classify(
        self,
        text: str,
        known_notes: list[str] | None = None,
        known_tags: list[str] | None = None,
    ) -> Classification:
        """Classify a written idea. Raises ClassificationError."""
        known_notes = known_notes or []
        context_block = (
            "Existing tags (reference data): "
            + json.dumps(known_tags or [], ensure_ascii=False)
            + "\nExisting notes (reference data): "
            + json.dumps(known_notes, ensure_ascii=False)
        )
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": CLASSIFY_PROMPT},
                {"role": "user", "content": f"{context_block}\n\nIdea:\n{text}"},
            ],
            "format": RESPONSE_SCHEMA,  # forces a JSON answer with our keys
            "stream": False,
            "keep_alive": KEEP_ALIVE,
            "options": {"temperature": 0.3},
        }

        last_error: Exception | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = await self._client.post(self._url, json=payload)
                if response.status_code == 404:
                    raise ClassificationError(
                        f"Ollama model '{self._model}' is not installed: run `ollama pull {self._model}`"
                    )
                response.raise_for_status()
                content = response.json().get("message", {}).get("content")
                return parse_response(content, known_notes)
            except httpx.ConnectError as exc:
                logger.error("Ollama is not reachable at %s: is the Ollama app running?", self._url)
                raise ClassificationError("Ollama is not running") from exc
            except ClassificationError as exc:
                last_error = exc
                if "not installed" in str(exc):
                    logger.error("%s", exc)
                    raise
            except (httpx.HTTPError, ValueError) as exc:  # timeout, 5xx, invalid JSON body
                last_error = exc
            logger.warning(
                "Ollama call failed (%s, attempt %d/%d): %s: %s",
                self._model, attempt, MAX_ATTEMPTS, type(last_error).__name__,
                " ".join(str(last_error).split())[:300],
            )
            if attempt < MAX_ATTEMPTS:
                await asyncio.sleep(self._retry_delay)

        raise ClassificationError("Ollama call failed") from last_error
