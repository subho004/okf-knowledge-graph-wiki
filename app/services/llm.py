"""Gemini (Google GenAI) client wrapper for all LLM + embedding calls.

Single place that talks to Gemini. Every pipeline stage and AI feature
depends on this service (injected), never on the raw SDK, so the model,
thinking level, and retry policy live in one spot.

Model: ``gemini-3.1-flash-lite`` with a configurable ``thinking_level``
(``low`` | ``high``). Embeddings: ``gemini-embedding-001``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from functools import lru_cache
from typing import cast

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.core.config import settings
from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)


def _parse_thinking_level(value: str) -> types.ThinkingLevel:
    """Map a config string (``low``/``medium``/``high``) to the SDK enum."""

    try:
        return types.ThinkingLevel[value.strip().upper()]
    except KeyError:
        logger.warning("Unknown thinking level %r; defaulting to LOW", value)
        return types.ThinkingLevel.LOW


class GeminiService:
    """Async wrapper around the Gemini generate + embed endpoints."""

    def __init__(
        self,
        client: genai.Client,
        model: str,
        thinking_level: str,
        embed_model: str,
        embed_dimensions: int,
    ) -> None:
        self._client = client
        self._model = model
        self._thinking_level = _parse_thinking_level(thinking_level)
        self._embed_model = embed_model
        self._embed_dimensions = embed_dimensions

    def _base_config(
        self, system_instruction: str | None = None
    ) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=system_instruction,
            thinking_config=types.ThinkingConfig(
                thinking_level=self._thinking_level
            ),
        )

    async def generate_structured[T: BaseModel](
        self,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
    ) -> T:
        """Return a validated Pydantic model via Gemini structured output."""

        config = self._base_config(system_instruction)
        config.response_mime_type = "application/json"
        config.response_schema = schema
        try:
            response = await self._client.aio.models.generate_content(
                model=self._model, contents=prompt, config=config
            )
        except Exception as exc:  # SDK raises provider-specific errors
            logger.exception("Gemini structured generation failed")
            raise ServiceUnavailableError("LLM request failed") from exc

        parsed = response.parsed
        if not isinstance(parsed, schema):
            logger.error("Gemini returned unparseable structured output")
            raise ServiceUnavailableError("LLM returned invalid structured output")
        return parsed

    async def generate_text(
        self, prompt: str, system_instruction: str | None = None
    ) -> str:
        """Return a plain-text completion."""

        try:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=prompt,
                config=self._base_config(system_instruction),
            )
        except Exception as exc:
            logger.exception("Gemini text generation failed")
            raise ServiceUnavailableError("LLM request failed") from exc
        return response.text or ""

    async def stream_text(
        self, prompt: str, system_instruction: str | None = None
    ) -> AsyncIterator[str]:
        """Yield response text chunks for SSE streaming."""

        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=self._model,
                contents=prompt,
                config=self._base_config(system_instruction),
            )
            async for chunk in stream:
                if chunk.text:
                    yield chunk.text
        except Exception as exc:
            logger.exception("Gemini streaming failed")
            raise ServiceUnavailableError("LLM streaming failed") from exc

    async def embed_texts(
        self, texts: Sequence[str], task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]:
        """Embed one or more texts, returning fixed-dimension float vectors.

        Use ``RETRIEVAL_DOCUMENT`` for stored pages and ``RETRIEVAL_QUERY``
        for search queries so the vectors sit in the same space.
        """

        try:
            response = await self._client.aio.models.embed_content(
                model=self._embed_model,
                contents=cast(types.ContentListUnion, list(texts)),
                config=types.EmbedContentConfig(
                    output_dimensionality=self._embed_dimensions,
                    task_type=task_type,
                ),
            )
        except Exception as exc:
            logger.exception("Gemini embedding failed")
            raise ServiceUnavailableError("Embedding request failed") from exc
        return [list(e.values or []) for e in response.embeddings or []]


@lru_cache(maxsize=1)
def get_gemini_service() -> GeminiService:
    """Build the singleton Gemini service from application settings."""

    if not settings.gemini_api_key:
        logger.warning("GEMINI_API_KEY is empty — LLM calls will fail")
    client = genai.Client(api_key=settings.gemini_api_key)
    return GeminiService(
        client=client,
        model=settings.gemini_model,
        thinking_level=settings.gemini_thinking,
        embed_model=settings.gemini_embed_model,
        embed_dimensions=settings.embed_dimensions,
    )


__all__ = ["GeminiService", "get_gemini_service"]
