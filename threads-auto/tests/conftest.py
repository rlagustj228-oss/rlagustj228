"""테스트 공통 픽스처. 실제 .env / 운영 DB 를 절대 건드리지 않는다."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# ---- 앱 모듈을 import 하기 "전에" 테스트용 환경변수를 심는다 ----
_TMP = Path(tempfile.mkdtemp(prefix="threads-auto-test-"))
os.environ.update(
    {
        "DATABASE_URL": f"sqlite:///{_TMP / 'test.db'}",
        "APP_ENV": "test",
        "SECRET_KEY": "test-secret-key-for-pytest-only-000000000000",
        "ADMIN_USERNAME": "admin",
        "ADMIN_PASSWORD": "test-password-1234",
        "AI_PROVIDER": "mock",
        "EMBEDDING_PROVIDER": "local",
        "SCHEDULER_ENABLED": "false",       # 테스트 중 자동 게시 금지
        "LOG_DIR": str(_TMP / "logs"),
        "TIMEZONE": "Asia/Seoul",
        "THREADS_APP_ID": "test-app-id",
        "THREADS_APP_SECRET": "test-app-secret",
        "THREADS_ACCESS_TOKEN": "",
        "THREADS_USER_ID": "",
        "DAILY_POST_LIMIT": "5",
        "MIN_INTERVAL_MINUTES": "0",
        "PUBLIC_BASE_URL": "http://testserver",
    }
)

from app import bootstrap  # noqa: E402
from app.ai.providers.mock import MockProvider  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.models import Base, ThreadsAccount  # noqa: E402
from app.services.settings_service import set_setting  # noqa: E402
from app.utils.crypto import encrypt  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    """테스트마다 스키마를 새로 만든다."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    bootstrap.run()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def account(db):
    """Threads 계정이 연결된 상태를 만든다."""
    from datetime import datetime, timedelta, timezone

    acc = ThreadsAccount(
        threads_user_id="9999",
        username="tester",
        access_token_enc=encrypt("TEST-LONG-LIVED-TOKEN"),
        token_expires_at=datetime.now(timezone.utc) + timedelta(days=60),
        scopes="threads_basic,threads_content_publish,threads_delete",
        is_active=True,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    return acc


@pytest.fixture
def mock_provider():
    return MockProvider()


@pytest.fixture
def client():
    """FastAPI TestClient (lifespan 없이 — 스케줄러를 띄우지 않는다)."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_client(client):
    """로그인까지 마친 클라이언트. CSRF 헤더도 자동으로 붙인다."""
    res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "test-password-1234"}
    )
    assert res.status_code == 200, res.text
    csrf = res.json()["csrf_token"]
    client.headers.update({"X-CSRF-Token": csrf})
    return client


@pytest.fixture
def no_interval(db):
    set_setting(db, "min_interval_minutes", 0, commit=True)
    return db
