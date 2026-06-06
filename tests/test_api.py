from fastapi.testclient import TestClient

from app.main import app, get_chat_service
from app.schemas import CacheInvalidationRequest, ChatRequest, ChatResponse


class FakeChatService:
    async def chat(self, request: ChatRequest, request_id: str) -> ChatResponse:
        return ChatResponse(
            source="llm",
            answer=f"answer for {request.prompt}",
            cache_entry_id="cache-1",
            similarity=None,
            request_id=request_id,
        )

    def invalidate(self, request: CacheInvalidationRequest) -> int:
        return 3


def override_service() -> FakeChatService:
    return FakeChatService()


def test_chat_endpoint_returns_request_id() -> None:
    app.dependency_overrides[get_chat_service] = override_service
    client = TestClient(app)

    response = client.post(
        "/v1/chat",
        headers={"X-Request-ID": "req-123"},
        json={
            "user_id": "u1",
            "tenant_id": "tenant",
            "department": "engineering",
            "project_id": "platform",
            "prompt": "How do I deploy Django on AKS?",
        },
    )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["source"] == "llm"
    assert response.json()["request_id"] == "req-123"


def test_invalidate_endpoint() -> None:
    app.dependency_overrides[get_chat_service] = override_service
    client = TestClient(app)

    response = client.post("/v1/cache/invalidate", json={"tenant_id": "tenant"})

    app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"invalidated_count": 3}

