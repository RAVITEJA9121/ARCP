from abc import ABC, abstractmethod
import asyncio
import json
import logging
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class ProviderError(RuntimeError):
    pass


class ChatProvider(ABC):
    @abstractmethod
    async def generate(self, prompt: str, metadata: dict[str, Any] | None = None) -> str:
        raise NotImplementedError


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed(self, text: str) -> list[float]:
        raise NotImplementedError


class OpenAICompatibleChatProvider(ChatProvider):
    def __init__(self, base_url: str, model: str, timeout_seconds: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def generate(self, prompt: str, metadata: dict[str, Any] | None = None) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "metadata": metadata or {},
        }
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(f"{self.base_url}/v1/chat/completions", json=payload)
        if response.status_code >= 400:
            raise ProviderError(f"Chat provider returned HTTP {response.status_code}: {response.text}")
        data = response.json()
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("Chat provider response did not match OpenAI-compatible schema") from exc


class OllamaChatProvider(ChatProvider):
    def __init__(self, base_url: str, model: str, timeout_seconds: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def generate(self, prompt: str, metadata: dict[str, Any] | None = None) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": (metadata or {}).get("ollama_options", {}),
        }
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(f"{self.base_url}/api/chat", json=payload)
        if response.status_code >= 400:
            raise ProviderError(f"Ollama returned HTTP {response.status_code}: {response.text}")
        data = response.json()
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise ProviderError("Ollama response did not match expected schema") from exc


class GeminiChatProvider(ChatProvider):
    def __init__(
        self,
        api_key: str | None,
        model: str,
        timeout_seconds: float,
        api_method: str,
        thinking_level: str | None,
        enable_google_search: bool,
        base_url: str = "https://generativelanguage.googleapis.com",
    ) -> None:
        if not api_key:
            raise ProviderError("GEMINI_API_KEY is required when CHAT_PROVIDER=gemini")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.api_method = api_method
        self.thinking_level = thinking_level
        self.enable_google_search = enable_google_search
        self.base_url = base_url.rstrip("/")

    _RETRYABLE_STATUS_CODES = {500, 502, 503, 529}
    _MAX_RETRIES = 3
    _RETRY_BASE_DELAY = 2.0  # seconds; doubles each attempt

    async def generate(self, prompt: str, metadata: dict[str, Any] | None = None) -> str:
        url = f"{self.base_url}/v1beta/models/{self.model}:{self.api_method}"
        payload: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ]
        }

        if self.thinking_level:
            payload["generationConfig"] = {
                "thinkingConfig": {
                    "thinkingLevel": self.thinking_level,
                }
            }
        if self.enable_google_search:
            payload["tools"] = [{"googleSearch": {}}]
        if metadata and metadata.get("gemini"):
            payload.update(metadata["gemini"])

        last_error: Exception | None = None
        for attempt in range(1, self._MAX_RETRIES + 1):
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    url,
                    params={"key": self.api_key},
                    headers={"Content-Type": "application/json"},
                    json=payload,
                )
            if response.status_code < 400:
                try:
                    return self._extract_text(response)
                except ProviderError as extract_err:
                    # Gemini returned 200 but with no usable text (e.g. all-thought
                    # response with no final answer chunks). Treat as retryable.
                    if attempt < self._MAX_RETRIES:
                        delay = self._RETRY_BASE_DELAY * (2 ** (attempt - 1))
                        logger.warning(
                            "Gemini returned empty answer on attempt %d/%d — retrying in %.1fs (%s)",
                            attempt, self._MAX_RETRIES, delay, extract_err,
                        )
                        await asyncio.sleep(delay)
                        last_error = extract_err
                        continue
                    raise
            if response.status_code in self._RETRYABLE_STATUS_CODES and attempt < self._MAX_RETRIES:
                delay = self._RETRY_BASE_DELAY * (2 ** (attempt - 1))
                logger.warning(
                    "Gemini API returned HTTP %s on attempt %d/%d — retrying in %.1fs",
                    response.status_code, attempt, self._MAX_RETRIES, delay,
                )
                await asyncio.sleep(delay)
                last_error = ProviderError(
                    f"Gemini API returned HTTP {response.status_code}: {response.text}"
                )
                continue
            raise ProviderError(f"Gemini API returned HTTP {response.status_code}: {response.text}")

        raise last_error or ProviderError("Gemini API failed after retries")

    @staticmethod
    def _extract_text(response: httpx.Response) -> str:
        content_type = response.headers.get("content-type", "")
        if "text/event-stream" in content_type:
            chunks = []
            for line in response.text.splitlines():
                if not line.startswith("data:"):
                    continue
                data = line.removeprefix("data:").strip()
                if data == "[DONE]":
                    continue
                chunks.append(GeminiChatProvider._extract_text_from_json(json.loads(data)))
            text = "".join(chunks).strip()
        else:
            data = response.json()
            chunks = data if isinstance(data, list) else [data]
            text = "".join(GeminiChatProvider._extract_text_from_json(item) for item in chunks).strip()

        if not text:
            # Edge case: entire response had only thought=True parts (no final answer
            # chunk emitted). Fall back to the full text including thought content so
            # callers get a response. The retry in generate() will attempt a clean call
            # first; this fallback is a last resort on the final attempt only.
            logger.warning(
                "Gemini response contained no non-thought text — falling back to full content"
            )
            if isinstance(data, list):
                text = "".join(
                    GeminiChatProvider._all_text_from_json(item) for item in data
                ).strip()
            else:
                text = GeminiChatProvider._all_text_from_json(data).strip()
        if not text:
            raise ProviderError("Gemini API response did not include text content")
        return text

    @staticmethod
    def _extract_text_from_json(data: dict[str, Any]) -> str:
        """Return only non-thought text parts from a single response chunk.
        Returns empty string for thought-only chunks (normal during streaming).
        """
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("Gemini API response did not match generateContent schema") from exc
        # Filter out thought=True parts — internal chain-of-thought traces from
        # HIGH/MEDIUM thinking mode must not be cached or served to callers.
        return "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and not part.get("thought", False)
        )

    @staticmethod
    def _all_text_from_json(data: dict[str, Any]) -> str:
        """Return all text parts (including thought) — used only as a last-resort fallback."""
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError):
            return ""
        return "".join(part.get("text", "") for part in parts if isinstance(part, dict))


class LocalEmbeddingProvider(EmbeddingProvider):
    def __init__(self, base_url: str, model: str, timeout_seconds: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def embed(self, text: str) -> list[float]:
        payload = {"model": self.model, "input": text}
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(f"{self.base_url}/v1/embeddings", json=payload)
        if response.status_code >= 400:
            raise ProviderError(f"Embedding provider returned HTTP {response.status_code}: {response.text}")
        data = response.json()
        try:
            embedding = data["data"][0]["embedding"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("Embedding provider response did not match OpenAI-compatible schema") from exc
        if not isinstance(embedding, list) or not embedding:
            raise ProviderError("Embedding provider returned an empty or invalid embedding")
        return [float(value) for value in embedding]


class OllamaEmbeddingProvider(EmbeddingProvider):
    def __init__(self, base_url: str, model: str, timeout_seconds: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def embed(self, text: str) -> list[float]:
        payload = {"model": self.model, "input": text}
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(f"{self.base_url}/api/embed", json=payload)
        if response.status_code >= 400:
            raise ProviderError(f"Ollama embedding provider returned HTTP {response.status_code}: {response.text}")
        data = response.json()
        embedding = self._extract_embedding(data)
        if not embedding:
            raise ProviderError("Ollama embedding provider returned an empty embedding")
        return [float(value) for value in embedding]

    @staticmethod
    def _extract_embedding(data: dict[str, Any]) -> list[float]:
        if isinstance(data.get("embeddings"), list) and data["embeddings"]:
            first = data["embeddings"][0]
            if isinstance(first, list):
                return first
        if isinstance(data.get("embedding"), list):
            return data["embedding"]
        raise ProviderError("Ollama embedding response did not match expected schema")


def build_chat_provider(settings: Settings) -> ChatProvider:
    base_url = str(settings.chat_base_url)
    if settings.chat_provider == "gemini":
        return GeminiChatProvider(
            api_key=settings.gemini_api_key,
            model=settings.chat_model,
            timeout_seconds=settings.chat_timeout_seconds,
            api_method=settings.gemini_api_method,
            thinking_level=settings.gemini_thinking_level,
            enable_google_search=settings.gemini_enable_google_search,
        )
    if settings.chat_provider == "ollama":
        return OllamaChatProvider(base_url, settings.chat_model, settings.chat_timeout_seconds)
    return OpenAICompatibleChatProvider(base_url, settings.chat_model, settings.chat_timeout_seconds)


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "ollama":
        return OllamaEmbeddingProvider(
            str(settings.embedding_base_url),
            settings.embedding_model,
            settings.embedding_timeout_seconds,
        )
    return LocalEmbeddingProvider(
        str(settings.embedding_base_url),
        settings.embedding_model,
        settings.embedding_timeout_seconds,
    )
