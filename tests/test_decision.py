from datetime import UTC, datetime, timedelta

from app.decision import is_fresh, is_scope_compatible, is_similarity_hit


def test_similarity_threshold_boundary() -> None:
    assert is_similarity_hit(0.90, 0.90)
    assert not is_similarity_hit(0.8999, 0.90)


def test_freshness_rejects_expired_and_invalidated_entries() -> None:
    current_time = datetime(2026, 6, 2, tzinfo=UTC)

    assert is_fresh(current_time + timedelta(seconds=1), None, current_time)
    assert not is_fresh(current_time, None, current_time)
    assert not is_fresh(current_time + timedelta(seconds=1), current_time, current_time)


def test_scope_requires_same_tenant_and_department() -> None:
    assert is_scope_compatible(
        request_tenant_id="acme",
        request_department="engineering",
        request_project_id="platform",
        entry_tenant_id="acme",
        entry_department="engineering",
        entry_project_id="platform",
    )
    assert not is_scope_compatible(
        request_tenant_id="acme",
        request_department="engineering",
        request_project_id="platform",
        entry_tenant_id="acme",
        entry_department="finance",
        entry_project_id="platform",
    )


def test_project_scoped_request_can_reuse_department_level_entry() -> None:
    assert is_scope_compatible(
        request_tenant_id="acme",
        request_department="engineering",
        request_project_id="platform",
        entry_tenant_id="acme",
        entry_department="engineering",
        entry_project_id=None,
    )


def test_unscoped_request_cannot_reuse_project_specific_entry() -> None:
    assert not is_scope_compatible(
        request_tenant_id="acme",
        request_department="engineering",
        request_project_id=None,
        entry_tenant_id="acme",
        entry_department="engineering",
        entry_project_id="platform",
    )

