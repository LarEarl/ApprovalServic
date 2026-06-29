from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.auth import AuthContext, Permission, require_permission
from app.database import get_db
from app.models import ApprovalAction
from app.schemas import ApprovalRequestOut, ApproveIn, CancelIn, CreateApprovalRequestIn, RejectIn
from app.service import (
    create_approval_request,
    decide_approval_request,
    get_approval_request,
    list_approval_requests,
    to_api_dict,
)


router = APIRouter()


@router.post(
    "/api/v1/workspaces/{workspace_id}/approval-requests",
    response_model=ApprovalRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def create_request(
    workspace_id: str,
    body: CreateApprovalRequestIn,
    response: Response,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission(Permission.CREATE)),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
) -> dict:
    entity, created = create_approval_request(
        db,
        workspace_id=workspace_id,
        auth=auth,
        payload=body,
        idempotency_key=idempotency_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return to_api_dict(entity)


@router.get(
    "/api/v1/workspaces/{workspace_id}/approval-requests",
    response_model=list[ApprovalRequestOut],
)
def list_requests(
    workspace_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission(Permission.READ)),
) -> list[dict]:
    _ = auth
    entities = list_approval_requests(db, workspace_id=workspace_id)
    return [to_api_dict(item) for item in entities]


@router.get(
    "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}",
    response_model=ApprovalRequestOut,
)
def get_request(
    workspace_id: str,
    request_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission(Permission.READ)),
) -> dict:
    _ = auth
    entity = get_approval_request(db, workspace_id=workspace_id, request_id=request_id)
    return to_api_dict(entity)


@router.post(
    "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/approve",
    response_model=ApprovalRequestOut,
)
def approve_request(
    workspace_id: str,
    request_id: str,
    body: ApproveIn,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission(Permission.DECIDE)),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    entity, _ = decide_approval_request(
        db,
        workspace_id=workspace_id,
        request_id=request_id,
        auth=auth,
        action=ApprovalAction.APPROVED,
        payload=body,
        idempotency_key=idempotency_key,
    )
    return to_api_dict(entity)


@router.post(
    "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/reject",
    response_model=ApprovalRequestOut,
)
def reject_request(
    workspace_id: str,
    request_id: str,
    body: RejectIn,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission(Permission.DECIDE)),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    entity, _ = decide_approval_request(
        db,
        workspace_id=workspace_id,
        request_id=request_id,
        auth=auth,
        action=ApprovalAction.REJECTED,
        payload=body,
        idempotency_key=idempotency_key,
    )
    return to_api_dict(entity)


@router.post(
    "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/cancel",
    response_model=ApprovalRequestOut,
)
def cancel_request(
    workspace_id: str,
    request_id: str,
    body: CancelIn,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission(Permission.CANCEL)),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    entity, _ = decide_approval_request(
        db,
        workspace_id=workspace_id,
        request_id=request_id,
        auth=auth,
        action=ApprovalAction.CANCELLED,
        payload=body,
        idempotency_key=idempotency_key,
    )
    return to_api_dict(entity)
