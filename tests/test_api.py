from tests.conftest import headers


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_get_list_flow(client):
    payload = {
        "sourceType": "publication",
        "sourceId": "pub_123",
        "title": "Instagram reel draft",
        "description": "Needs final approval",
        "reviewerUserIds": ["usr_1", "usr_2"],
    }
    create = client.post(
        "/api/v1/workspaces/ws_1/approval-requests",
        headers=headers(idem_key="create-1"),
        json=payload,
    )
    assert create.status_code == 201
    body = create.json()
    request_id = body["id"]
    assert body["status"] == "pending"

    get_one = client.get(
        f"/api/v1/workspaces/ws_1/approval-requests/{request_id}",
        headers=headers(actions="approval:read"),
    )
    assert get_one.status_code == 200
    assert get_one.json()["id"] == request_id

    list_resp = client.get(
        "/api/v1/workspaces/ws_1/approval-requests",
        headers=headers(actions="approval:read"),
    )
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1


def test_create_idempotency_replay(client):
    payload = {
        "sourceType": "publication",
        "sourceId": "pub_123",
        "title": "Instagram reel draft",
        "description": "Needs final approval",
        "reviewerUserIds": ["usr_1", "usr_2"],
    }

    first = client.post(
        "/api/v1/workspaces/ws_1/approval-requests",
        headers=headers(idem_key="create-dup"),
        json=payload,
    )
    second = client.post(
        "/api/v1/workspaces/ws_1/approval-requests",
        headers=headers(idem_key="create-dup"),
        json=payload,
    )

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


def test_workspace_isolation_and_auth_workspace_match(client):
    payload = {
        "sourceType": "publication",
        "sourceId": "pub_123",
        "title": "Instagram reel draft",
        "description": "Needs final approval",
        "reviewerUserIds": ["usr_1", "usr_2"],
    }
    create = client.post(
        "/api/v1/workspaces/ws_1/approval-requests",
        headers=headers(workspace_id="ws_1", idem_key="ws-test"),
        json=payload,
    )
    request_id = create.json()["id"]

    wrong_workspace_read = client.get(
        f"/api/v1/workspaces/ws_2/approval-requests/{request_id}",
        headers=headers(workspace_id="ws_2", actions="approval:read"),
    )
    assert wrong_workspace_read.status_code == 404

    mismatch_auth = client.get(
        f"/api/v1/workspaces/ws_1/approval-requests/{request_id}",
        headers=headers(workspace_id="ws_2", actions="approval:read"),
    )
    assert mismatch_auth.status_code == 403


def test_final_state_is_immutable(client):
    payload = {
        "sourceType": "publication",
        "sourceId": "pub_123",
        "title": "Instagram reel draft",
        "description": "Needs final approval",
        "reviewerUserIds": ["usr_1", "usr_2"],
    }
    create = client.post(
        "/api/v1/workspaces/ws_1/approval-requests",
        headers=headers(idem_key="create-final"),
        json=payload,
    )
    request_id = create.json()["id"]

    approve = client.post(
        f"/api/v1/workspaces/ws_1/approval-requests/{request_id}/approve",
        headers=headers(actions="approval:decide"),
        json={"comment": "Approved"},
    )
    assert approve.status_code == 200
    assert approve.json()["status"] == "approved"

    reject_after_approve = client.post(
        f"/api/v1/workspaces/ws_1/approval-requests/{request_id}/reject",
        headers=headers(actions="approval:decide"),
        json={"reason": "Too late"},
    )
    assert reject_after_approve.status_code == 409


def test_permission_checks(client):
    payload = {
        "sourceType": "publication",
        "sourceId": "pub_123",
        "title": "Instagram reel draft",
        "description": "Needs final approval",
        "reviewerUserIds": ["usr_1", "usr_2"],
    }

    create_without_permission = client.post(
        "/api/v1/workspaces/ws_1/approval-requests",
        headers=headers(actions="approval:read", idem_key="no-create"),
        json=payload,
    )
    assert create_without_permission.status_code == 403


def test_cancel_requires_cancel_permission(client):
    payload = {
        "sourceType": "publication",
        "sourceId": "pub_123",
        "title": "Instagram reel draft",
        "description": "Needs final approval",
        "reviewerUserIds": ["usr_1", "usr_2"],
    }
    create = client.post(
        "/api/v1/workspaces/ws_1/approval-requests",
        headers=headers(idem_key="create-cancel"),
        json=payload,
    )
    request_id = create.json()["id"]

    cancel_no_permission = client.post(
        f"/api/v1/workspaces/ws_1/approval-requests/{request_id}/cancel",
        headers=headers(actions="approval:decide"),
        json={"reason": "Draft was removed"},
    )
    assert cancel_no_permission.status_code == 403

    cancel_ok = client.post(
        f"/api/v1/workspaces/ws_1/approval-requests/{request_id}/cancel",
        headers=headers(actions="approval:cancel"),
        json={"reason": "Draft was removed"},
    )
    assert cancel_ok.status_code == 200
    assert cancel_ok.json()["status"] == "cancelled"
