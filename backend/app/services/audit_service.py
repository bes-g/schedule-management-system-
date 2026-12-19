"""Helper for transaction-bound audit records."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AuditLog


def record_audit(
    db: Session,
    actor_name: str,
    action: str,
    entity_type: str,
    entity_id: int | str,
    summary: str,
) -> AuditLog:
    """Add one audit row to the caller's transaction so failed writes roll back together."""
    row = AuditLog(
        actor_name=actor_name,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        summary=summary[:500],
    )
    db.add(row)
    return row
