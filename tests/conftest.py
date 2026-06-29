from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path) -> Generator[TestClient, None, None]:
    db_file = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def headers(
    workspace_id: str = "ws_1",
    user_id: str = "usr_1",
    actions: str = "approval:read,approval:create,approval:decide,approval:cancel",
    idem_key: str | None = None,
) -> dict[str, str]:
    data = {
        "X-Workspace-Id": workspace_id,
        "X-User-Id": user_id,
        "X-Actions": actions,
    }
    if idem_key:
        data["Idempotency-Key"] = idem_key
    return data
