import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import AuditLog


def record_audit_log(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    action: str,
    actor_id: int | None,
    changes: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an audit log entry in the current database transaction."""
    entry = AuditLog(
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        actor_id=actor_id,
        changes_json=json.dumps(changes, default=str) if changes is not None else None,
    )
    db.add(entry)
    return entry
