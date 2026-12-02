from sqlalchemy.orm import Session
from app.models import AuditLog
from typing import Optional, Dict, Any


def log_audit(
    db: Session,
    *,
    user_id: Optional[str],
    username: Optional[str],
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    outcome: str = "SUCCESS",
    event_detail: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        username=username,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        outcome=outcome,
        event_detail=event_detail or {},
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
