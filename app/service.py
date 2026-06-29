from __future__ import annotations

import hashlib
import json
from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import AuthContext
from app.models import (
    ApprovalAction,
    ApprovalRequest,
    ApprovalRequestEvent,
    ApprovalStatus,
    IdempotencyRecord,
    OutboxEvent,
)
from app.redaction import redact_sensitive_text, sanitize_payload
from app.schemas import ApproveIn, CancelIn, CreateApprovalRequestIn, RejectIn


def _stable_hash(payload: dict) -> str:
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _request_to_payload(request: ApprovalRequest) -> dict:
    return {
        "id": request.id,
        "workspaceId": request.workspace_id,
        "status": request.status,
        "sourceType": request.source_type,
        "sourceId": request.source_id,
        "updatedAt": request.updated_at.isoformat(),
    }


def _write_audit_and_outbox(
    db: Session,
    *,
    request: ApprovalRequest,
    actor_user_id: str,
    action: ApprovalAction,
    details: dict,
) -> None:
    payload = sanitize_payload(details)
    payload_json = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))

    db.add(
        ApprovalRequestEvent(
            request_id=request.id,
            workspace_id=request.workspace_id,
            actor_user_id=actor_user_id,
            action=action.value,
            payload_json=payload_json,
        )
    )

    outbox_payload = {
        "request": _request_to_payload(request),
        "action": action.value,
        "actorUserId": actor_user_id,
    }
    db.add(
        OutboxEvent(
            workspace_id=request.workspace_id,
            aggregate_type="approval_request",
            aggregate_id=request.id,
            event_type=f"approval_request.{action.value}",
            payload_json=json.dumps(sanitize_payload(outbox_payload), ensure_ascii=True, separators=(",", ":")),
        )
    )


def _find_idempotent_request(
    db: Session,
    *,
    workspace_id: str,
    user_id: str,
    action: str,
    idempotency_key: str,
    request_hash: str,
) -> ApprovalRequest | None:
    record = (
        db.query(IdempotencyRecord)
        .filter(
            IdempotencyRecord.workspace_id == workspace_id,
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.action == action,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
        .one_or_none()
    )
    if record is None:
        return None

    if record.request_hash != request_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency key was already used with different payload",
        )

    return (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.id == record.approval_request_id,
            ApprovalRequest.workspace_id == workspace_id,
        )
        .one_or_none()
    )


def create_approval_request(
    db: Session,
    *,
    workspace_id: str,
    auth: AuthContext,
    payload: CreateApprovalRequestIn,
    idempotency_key: str,
) -> tuple[ApprovalRequest, bool]:
    normalized = payload.model_dump(mode="json", by_alias=False)
    request_hash = _stable_hash(normalized)

    existing = _find_idempotent_request(
        db,
        workspace_id=workspace_id,
        user_id=auth.user_id,
        action="create_request",
        idempotency_key=idempotency_key,
        request_hash=request_hash,
    )
    if existing is not None:
        return existing, False

    now = datetime.utcnow()
    created = ApprovalRequest(
        id=f"arq_{uuid4().hex}",
        workspace_id=workspace_id,
        source_type=payload.source_type,
        source_id=payload.source_id,
        title=redact_sensitive_text(payload.title) or "",
        description=redact_sensitive_text(payload.description),
        reviewer_user_ids_json=json.dumps(payload.reviewer_user_ids, ensure_ascii=True),
        status=ApprovalStatus.PENDING.value,
        created_by_user_id=auth.user_id,
        created_at=now,
        updated_at=now,
    )
    db.add(created)
    db.flush()

    db.add(
        IdempotencyRecord(
            workspace_id=workspace_id,
            user_id=auth.user_id,
            action="create_request",
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            approval_request_id=created.id,
        )
    )

    _write_audit_and_outbox(
        db,
        request=created,
        actor_user_id=auth.user_id,
        action=ApprovalAction.CREATED,
        details={
            "title": created.title,
            "sourceType": created.source_type,
            "reviewers": payload.reviewer_user_ids,
        },
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        replay = _find_idempotent_request(
            db,
            workspace_id=workspace_id,
            user_id=auth.user_id,
            action="create_request",
            idempotency_key=idempotency_key,
            request_hash=request_hash,
        )
        if replay is None:
            raise
        return replay, False

    db.refresh(created)
    return created, True


def list_approval_requests(db: Session, *, workspace_id: str) -> list[ApprovalRequest]:
    return (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.workspace_id == workspace_id)
        .order_by(ApprovalRequest.created_at.desc())
        .all()
    )


def get_approval_request(db: Session, *, workspace_id: str, request_id: str) -> ApprovalRequest:
    entity = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.workspace_id == workspace_id, ApprovalRequest.id == request_id)
        .one_or_none()
    )
    if entity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    return entity


def decide_approval_request(
    db: Session,
    *,
    workspace_id: str,
    request_id: str,
    auth: AuthContext,
    action: ApprovalAction,
    payload: ApproveIn | RejectIn | CancelIn,
    idempotency_key: str | None,
) -> tuple[ApprovalRequest, bool]:
    normalized = payload.model_dump(mode="json")
    request_hash = _stable_hash(normalized)

    if idempotency_key:
        existing = _find_idempotent_request(
            db,
            workspace_id=workspace_id,
            user_id=auth.user_id,
            action=f"decide_{action.value}_{request_id}",
            idempotency_key=idempotency_key,
            request_hash=request_hash,
        )
        if existing is not None:
            return existing, False

    entity = get_approval_request(db, workspace_id=workspace_id, request_id=request_id)

    if entity.status != ApprovalStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval request already finalized with status '{entity.status}'",
        )

    now = datetime.utcnow()
    entity.updated_at = now
    entity.finalized_at = now
    entity.decision_by_user_id = auth.user_id

    details: dict
    if action == ApprovalAction.APPROVED:
        entity.status = ApprovalStatus.APPROVED.value
        entity.decision_comment = redact_sensitive_text(payload.comment)
        entity.decision_reason = None
        details = {"comment": entity.decision_comment}
    elif action == ApprovalAction.REJECTED:
        entity.status = ApprovalStatus.REJECTED.value
        entity.decision_reason = redact_sensitive_text(payload.reason)
        entity.decision_comment = None
        details = {"reason": entity.decision_reason}
    elif action == ApprovalAction.CANCELLED:
        entity.status = ApprovalStatus.CANCELLED.value
        entity.decision_reason = redact_sensitive_text(payload.reason)
        entity.decision_comment = None
        details = {"reason": entity.decision_reason}
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported decision action")

    if idempotency_key:
        db.add(
            IdempotencyRecord(
                workspace_id=workspace_id,
                user_id=auth.user_id,
                action=f"decide_{action.value}_{request_id}",
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                approval_request_id=entity.id,
            )
        )

    _write_audit_and_outbox(
        db,
        request=entity,
        actor_user_id=auth.user_id,
        action=action,
        details=details,
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if idempotency_key:
            replay = _find_idempotent_request(
                db,
                workspace_id=workspace_id,
                user_id=auth.user_id,
                action=f"decide_{action.value}_{request_id}",
                idempotency_key=idempotency_key,
                request_hash=request_hash,
            )
            if replay is not None:
                return replay, False
        raise

    db.refresh(entity)
    return entity, True


def to_api_dict(entity: ApprovalRequest) -> dict:
    reviewer_ids: list[str] = []
    try:
        raw = json.loads(entity.reviewer_user_ids_json)
        if isinstance(raw, list):
            reviewer_ids = [str(v) for v in raw]
    except json.JSONDecodeError:
        reviewer_ids = []

    return {
        "id": entity.id,
        "workspaceId": entity.workspace_id,
        "sourceType": entity.source_type,
        "sourceId": entity.source_id,
        "title": entity.title,
        "description": entity.description,
        "reviewerUserIds": reviewer_ids,
        "status": entity.status,
        "createdByUserId": entity.created_by_user_id,
        "decisionByUserId": entity.decision_by_user_id,
        "decisionComment": entity.decision_comment,
        "decisionReason": entity.decision_reason,
        "createdAt": entity.created_at,
        "updatedAt": entity.updated_at,
        "finalizedAt": entity.finalized_at,
    }
