from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.cache import ChatService, analytics_summary
from app.config import Settings, get_settings
from app.database import get_db
from app.logging_config import configure_logging
from app.providers import ProviderError, build_chat_provider, build_embedding_provider
from app.schemas import (
    AnalyticsSummary,
    CacheInvalidationRequest,
    CacheInvalidationResponse,
    ChatRequest,
    ChatResponse,
    HealthResponse,
)

settings = get_settings()
configure_logging(settings.log_level)

app = FastAPI(
    title="AI Response Caching Platform",
    version="0.1.0",
    description="Semantic response cache gateway for local or network-hosted LLMs.",
)


def get_chat_service(
    db: Session = Depends(get_db),
    current_settings: Settings = Depends(get_settings),
) -> ChatService:
    return ChatService(
        db=db,
        settings=current_settings,
        chat_provider=build_chat_provider(current_settings),
        embedding_provider=build_embedding_provider(current_settings),
    )


@app.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)) -> HealthResponse:
    db.execute(text("SELECT 1"))
    return HealthResponse(status="ok")


@app.post("/v1/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    x_request_id: str | None = Header(default=None),
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    request_id = x_request_id or str(uuid4())
    try:
        return await service.chat(request, request_id)
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@app.post("/v1/cache/invalidate", response_model=CacheInvalidationResponse)
def invalidate_cache(
    request: CacheInvalidationRequest,
    service: ChatService = Depends(get_chat_service),
) -> CacheInvalidationResponse:
    try:
        invalidated_count = service.invalidate(request)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return CacheInvalidationResponse(invalidated_count=invalidated_count)


@app.get("/v1/analytics/summary", response_model=AnalyticsSummary)
def get_analytics_summary(db: Session = Depends(get_db)) -> AnalyticsSummary:
    return AnalyticsSummary(**analytics_summary(db))

