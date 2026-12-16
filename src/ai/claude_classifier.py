"""Idea classification (title, summary, tags, links) with Anthropic Claude API."""

import asyncio
import json
import logging
from typing import Any

import httpx

from src.ai.classifier import (
    CLASSIFY_PROMPT,
    Classification,
    ClassificationError,
    parse_response,
    MAX_ATTEMPTS,
)

logger = logging.getLogger(__name__)

DEFAULT_CLAUDE_MODEL = "claude-sonnet-4-20250514"
FALLBACK_CLAUDE_MODEL = "claude-haiku-4-5-20251001"
REQUEST_TIMEOUT_SECONDS = 60
RETRY_DELAY_SECONDS = 2.0
API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
MAX_TOKENS = 1024


class ClaudeClassifier:
    """Same interface as IdeaClassifier and OllamaClassifier, but uses Anthropic Claude."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_CLAUDE_MODEL,
        fallback_model: str | None = FALLBACK_CLAUDE_MODEL,
        retry_delay: float = RETRY_DELAY_SECONDS,
    ) -> None:
        self._api_key = api_key
        self._models = [model] + (
            [fallback_model] if fallback_model and fallback_model != model else []
        )
        self._retry_delay = retry_delay
        self._client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS)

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
        user_message = f"{context_block}\n\nIdea:\n{text}"

        last_error: Exception | None = None
        for model in self._models:
            delay = self._retry_delay
            for attempt in range(1, MAX_ATTEMPTS + 1):
                try:
                    response = await self._call_api(model, user_message)
                    return parse_response(response, known_notes)
                except Exception as exc:
                    last_error = exc
                    detail = " ".join(str(exc).split())[:400]
                    if self._api_key:
                        detail = detail.replace(self._api_key, "***")
                    logger.warning(
                        "Claude call failed (%s, attempt %d/%d): %s: %s",
                        model, attempt, MAX_ATTEMPTS, type(exc).__name__, detail,
                    )
                    if attempt < MAX_ATTEMPTS:
                        await asyncio.sleep(delay)
                        delay *= 2

        raise ClassificationError("Claude call failed") from last_error

    async def _call_api(self, model: str, user_message: str) -> str:
        """Make a single API call to Claude. Returns the text response."""
        payload = {
            "model": model,
            "max_tokens": MAX_TOKENS,
            "system": CLASSIFY_PROMPT + "\n\nAnswer with a JSON object only, no other text.",
            "messages": [{"role": "user", "content": user_message}],
            "temperature": 0.3,
        }
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }
        response = await self._client.post(API_URL, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

        # Extract text from Claude's response format
        content = data.get("content", [])
        if not content:
            raise ClassificationError("Empty response from Claude")
        text = content[0].get("text", "")
        # Claude may wrap JSON in ```json ... ``` markers
        if text.strip().startswith("```"):
            text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return text
