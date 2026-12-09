"""Audit writes in the same transaction as each administrative mutation."""
import json
from app.infra.db.models import AdminAuditLog
from app.infra.observability import request_id


def snapshot(row, fields):
    return {name: getattr(row, name) for name in fields}


def audit(db, actor, action, target_type, target_id, before=None, after=None):
    db.add(AdminAuditLog(
        admin_id=actor.id, action=action, target_type=target_type, target_id=target_id,
        before_json=json.dumps(before, ensure_ascii=False, default=str) if before is not None else None,
        after_json=json.dumps(after, ensure_ascii=False, default=str) if after is not None else None,
        request_id=request_id.get(),
    ))
