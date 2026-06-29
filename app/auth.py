from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from fastapi import HTTPException, Request, status


class Permission(str, Enum):
    READ = "approval:read"
    CREATE = "approval:create"
    DECIDE = "approval:decide"
    CANCEL = "approval:cancel"


@dataclass(frozen=True)
class AuthContext:
    workspace_id: str
    user_id: str
    permissions: set[str]


def _parse_permissions(raw_value: str) -> set[str]:
    values = [p.strip() for p in raw_value.split(",") if p.strip()]
    return set(values)


def require_permission(required: Permission) -> Callable[[Request], AuthContext]:
    def dependency(request: Request) -> AuthContext:
        workspace_id = request.headers.get("X-Workspace-Id")
        user_id = request.headers.get("X-User-Id")
        actions_raw = request.headers.get("X-Actions")

        if not workspace_id or not user_id or not actions_raw:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Auth stub headers are required: X-Workspace-Id, X-User-Id, X-Actions",
            )

        path_workspace_id = request.path_params.get("workspace_id")
        if path_workspace_id and workspace_id != path_workspace_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Workspace from auth context does not match path workspace",
            )

        permissions = _parse_permissions(actions_raw)
        if required.value not in permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permission: {required.value}",
            )

        return AuthContext(workspace_id=workspace_id, user_id=user_id, permissions=permissions)

    return dependency
