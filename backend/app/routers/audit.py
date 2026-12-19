"""Read-only audit log endpoints for administrators."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, AuditLog
from app.schemas import AuditLogOut
from app.security import require_admin

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    entity_type: str | None = Query(default=None),
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type.strip().lower())
    rows = db.scalars(stmt).all()
    return [AuditLogOut.model_validate(row, from_attributes=True) for row in rows]
