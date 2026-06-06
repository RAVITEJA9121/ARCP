from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.decision import is_similarity_hit
from app.models import CacheEntry, RequestLog
from app.providers import ChatProvider, EmbeddingProvider
from app.schemas import CacheInvalidationRequest, ChatRequest, ChatResponse


def now_utc() -> datetime:
    return datetime.now(UTC)


def prompt_hash(prompt: str) -> str:
    return sha256(prompt.strip().encode("utf-8")).hexdigest()


def estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


@dataclass(frozen=True)
class CacheCandidate:
    entry: CacheEntry
    similarity: float


class ChatService:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        chat_provider: ChatProvider,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self.db = db
        self.settings = settings
        self.chat_provider = chat_provider
        self.embedding_provider = embedding_provider

    async def chat(self, request: ChatRequest, request_id: str) -> ChatResponse:
        embedding = await self.embedding_provider.embed(request.prompt)
        candidate = self.find_cache_candidate(request, embedding)

        if candidate is not None:
            tokens_saved = estimate_tokens(candidate.entry.answer)
            self.log_request(
                request=request,
                request_id=request_id,
                source="cache",
                similarity=candidate.similarity,
                cache_entry_id=candidate.entry.id,
                tokens_saved=tokens_saved,
            )
            self.db.commit()
            return ChatResponse(
                source="cache",
                answer=candidate.entry.answer,
                cache_entry_id=candidate.entry.id,
                similarity=candidate.similarity,
                request_id=request_id,
            )

        answer = await self.chat_provider.generate(request.prompt, request.metadata)
        entry = self.create_cache_entry(request, embedding, answer)
        self.log_request(
            request=request,
            request_id=request_id,
            source="llm",
            similarity=None,
            cache_entry_id=entry.id,
            tokens_saved=0,
        )
        self.db.commit()
        return ChatResponse(
            source="llm",
            answer=answer,
            cache_entry_id=entry.id,
            similarity=None,
            request_id=request_id,
        )

    def find_cache_candidate(
        self,
        request: ChatRequest,
        embedding: list[float],
    ) -> CacheCandidate | None:
        distance = CacheEntry.embedding.cosine_distance(embedding).label("distance")
        statement = (
            select(CacheEntry, distance)
            .where(
                CacheEntry.tenant_id == request.tenant_id,
                CacheEntry.department == request.department,
                CacheEntry.invalidated_at.is_(None),
                CacheEntry.expires_at > now_utc(),
                self._project_scope_filter(request.project_id),
            )
            .order_by(distance)
            .limit(1)
        )
        row = self.db.execute(statement).first()
        if row is None:
            return None
        entry, distance_value = row
        similarity = 1 - float(distance_value)
        if not is_similarity_hit(similarity, self.settings.similarity_threshold):
            return None
        return CacheCandidate(entry=entry, similarity=round(similarity, 6))

    def create_cache_entry(
        self,
        request: ChatRequest,
        embedding: list[float],
        answer: str,
    ) -> CacheEntry:
        timestamp = now_utc()
        entry = CacheEntry(
            id=str(uuid4()),
            tenant_id=request.tenant_id,
            department=request.department,
            project_id=request.project_id,
            user_id=request.user_id,
            prompt=request.prompt,
            prompt_hash=prompt_hash(request.prompt),
            embedding=embedding,
            answer=answer,
            entry_metadata=request.metadata,
            confidence=None,
            source_model=self.settings.chat_model,
            document_fingerprint=request.metadata.get("document_fingerprint"),
            created_at=timestamp,
            updated_at=timestamp,
            expires_at=timestamp + timedelta(seconds=self.settings.cache_ttl_seconds),
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def log_request(
        self,
        request: ChatRequest,
        request_id: str,
        source: str,
        similarity: float | None,
        cache_entry_id: str,
        tokens_saved: int,
    ) -> None:
        log = RequestLog(
            id=str(uuid4()),
            request_id=request_id,
            tenant_id=request.tenant_id,
            department=request.department,
            project_id=request.project_id,
            user_id=request.user_id,
            prompt_hash=prompt_hash(request.prompt),
            source=source,
            similarity=similarity,
            cache_entry_id=cache_entry_id,
            tokens_saved_estimate=tokens_saved,
            cost_saved_estimate=(tokens_saved / 1000) * self.settings.estimated_llm_cost_per_1k_tokens,
            created_at=now_utc(),
        )
        self.db.add(log)

    def invalidate(self, request: CacheInvalidationRequest) -> int:
        if not any([request.cache_entry_id, request.tenant_id, request.department, request.project_id]):
            raise ValueError("At least one invalidation filter is required")

        filters: list[Any] = [CacheEntry.invalidated_at.is_(None)]
        if request.cache_entry_id:
            filters.append(CacheEntry.id == request.cache_entry_id)
        if request.tenant_id:
            filters.append(CacheEntry.tenant_id == request.tenant_id)
        if request.department:
            filters.append(CacheEntry.department == request.department)
        if request.project_id:
            filters.append(CacheEntry.project_id == request.project_id)

        result = self.db.execute(
            update(CacheEntry).where(and_(*filters)).values(invalidated_at=now_utc(), updated_at=now_utc())
        )
        self.db.commit()
        return int(result.rowcount or 0)

    @staticmethod
    def _project_scope_filter(project_id: str | None) -> Any:
        if project_id is None:
            return CacheEntry.project_id.is_(None)
        return or_(CacheEntry.project_id == project_id, CacheEntry.project_id.is_(None))


def analytics_summary(db: Session) -> dict[str, float | int]:
    request_count = db.scalar(select(func.count(RequestLog.id))) or 0
    cache_hit_count = db.scalar(select(func.count(RequestLog.id)).where(RequestLog.source == "cache")) or 0
    llm_invocation_count = db.scalar(select(func.count(RequestLog.id)).where(RequestLog.source == "llm")) or 0
    tokens_saved = db.scalar(select(func.coalesce(func.sum(RequestLog.tokens_saved_estimate), 0))) or 0
    cost_saved = db.scalar(select(func.coalesce(func.sum(RequestLog.cost_saved_estimate), 0))) or 0.0
    repeated_prompt_count = (
        db.scalar(
            select(func.count()).select_from(
                select(RequestLog.prompt_hash)
                .group_by(RequestLog.prompt_hash)
                .having(func.count(RequestLog.id) > 1)
                .subquery()
            )
        )
        or 0
    )
    return {
        "request_count": request_count,
        "cache_hit_count": cache_hit_count,
        "llm_invocation_count": llm_invocation_count,
        "cache_hit_rate": round(cache_hit_count / request_count, 6) if request_count else 0.0,
        "tokens_saved_estimate": tokens_saved,
        "cost_saved_estimate": round(float(cost_saved), 6),
        "repeated_prompt_count": repeated_prompt_count,
    }
