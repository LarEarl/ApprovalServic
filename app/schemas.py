from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import ApprovalStatus, SourceType


class CreateApprovalRequestIn(BaseModel):
    source_type: SourceType = Field(alias="sourceType")
    source_id: str = Field(alias="sourceId", min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    reviewer_user_ids: list[str] = Field(alias="reviewerUserIds", min_length=1)

    model_config = ConfigDict(populate_by_name=True)


class ApproveIn(BaseModel):
    comment: str = Field(min_length=1, max_length=5000)


class RejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=5000)


class CancelIn(BaseModel):
    reason: str = Field(min_length=1, max_length=5000)


class ApprovalRequestOut(BaseModel):
    id: str
    workspace_id: str = Field(alias="workspaceId")
    source_type: str = Field(alias="sourceType")
    source_id: str = Field(alias="sourceId")
    title: str
    description: str | None
    reviewer_user_ids: list[str] = Field(alias="reviewerUserIds")
    status: ApprovalStatus
    created_by_user_id: str = Field(alias="createdByUserId")
    decision_by_user_id: str | None = Field(alias="decisionByUserId")
    decision_comment: str | None = Field(alias="decisionComment")
    decision_reason: str | None = Field(alias="decisionReason")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    finalized_at: datetime | None = Field(alias="finalizedAt")

    model_config = ConfigDict(populate_by_name=True)
