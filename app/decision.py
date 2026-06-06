from datetime import UTC, datetime


def is_fresh(expires_at: datetime, invalidated_at: datetime | None, current_time: datetime | None = None) -> bool:
    current_time = current_time or datetime.now(UTC)
    return invalidated_at is None and expires_at > current_time


def is_similarity_hit(similarity: float, threshold: float) -> bool:
    return similarity >= threshold


def is_scope_compatible(
    *,
    request_tenant_id: str,
    request_department: str,
    request_project_id: str | None,
    entry_tenant_id: str,
    entry_department: str,
    entry_project_id: str | None,
) -> bool:
    if request_tenant_id != entry_tenant_id or request_department != entry_department:
        return False
    if request_project_id is None:
        return entry_project_id is None
    return entry_project_id in {None, request_project_id}

