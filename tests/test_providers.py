import httpx
import pytest

from app.providers import (
    GeminiChatProvider,
    LocalEmbeddingProvider,
    OllamaEmbeddingProvider,
    OllamaChatProvider,
    OpenAICompatibleChatProvider,
    ProviderError,
)


class MockTransport:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status_code, json=self.payload, request=request)


@pytest.mark.asyncio
async def test_openai_compatible_chat_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = MockTransport({"choices": [{"message": {"content": "cached infra answer"}}]})
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(transport)),
    )

    provider = OpenAICompatibleChatProvider("http://llm.local", "gemma", 5)

    assert await provider.generate("hello") == "cached infra answer"
    assert transport.requests[0].url.path == "/v1/chat/completions"


@pytest.mark.asyncio
async def test_ollama_chat_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = MockTransport({"message": {"content": "ollama answer"}})
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(transport)),
    )

    provider = OllamaChatProvider("http://ollama.local", "gemma", 5)

    assert await provider.generate("hello") == "ollama answer"
    assert transport.requests[0].url.path == "/api/chat"


@pytest.mark.asyncio
async def test_gemini_chat_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = MockTransport({"candidates": [{"content": {"parts": [{"text": "gemini answer"}]}}]})
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(transport)),
    )

    provider = GeminiChatProvider(
        api_key="test-key",
        model="gemma-4-31b-it",
        timeout_seconds=5,
        api_method="streamGenerateContent",
        thinking_level="HIGH",
        enable_google_search=True,
    )

    assert await provider.generate("hello") == "gemini answer"
    request = transport.requests[0]
    assert request.url.path == "/v1beta/models/gemma-4-31b-it:streamGenerateContent"
    assert request.url.params["key"] == "test-key"
    body = json_from_request(request)
    assert body["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "HIGH"
    assert body["tools"] == [{"googleSearch": {}}]


@pytest.mark.asyncio
async def test_gemini_streaming_sse_response(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = 'data: {"candidates":[{"content":{"parts":[{"text":"hello "}]}}]}\n\n'
        payload += 'data: {"candidates":[{"content":{"parts":[{"text":"world"}]}}]}\n\n'
        return httpx.Response(200, content=payload, headers={"content-type": "text/event-stream"}, request=request)

    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(handler)),
    )

    provider = GeminiChatProvider(
        api_key="test-key",
        model="gemma-4-31b-it",
        timeout_seconds=5,
        api_method="streamGenerateContent",
        thinking_level=None,
        enable_google_search=False,
    )

    assert await provider.generate("hello") == "hello world"


@pytest.mark.asyncio
async def test_embedding_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = MockTransport({"data": [{"embedding": [0.1, 0.2, 0.3]}]})
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(transport)),
    )

    provider = LocalEmbeddingProvider("http://embed.local", "nomic", 5)

    assert await provider.embed("hello") == [0.1, 0.2, 0.3]
    assert transport.requests[0].url.path == "/v1/embeddings"


@pytest.mark.asyncio
async def test_ollama_embedding_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = MockTransport({"embeddings": [[0.4, 0.5, 0.6]]})
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(transport)),
    )

    provider = OllamaEmbeddingProvider("http://ollama.local", "nomic-embed-text", 5)

    assert await provider.embed("hello") == [0.4, 0.5, 0.6]
    assert transport.requests[0].url.path == "/api/embed"


@pytest.mark.asyncio
async def test_provider_error_on_bad_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = MockTransport({"unexpected": "shape"})
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(transport)),
    )

    provider = OpenAICompatibleChatProvider("http://llm.local", "gemma", 5)

    with pytest.raises(ProviderError):
        await provider.generate("hello")


def json_from_request(request: httpx.Request) -> dict:
    import json

    return json.loads(request.content.decode("utf-8"))
