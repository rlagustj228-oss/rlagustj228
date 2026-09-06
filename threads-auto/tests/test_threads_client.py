"""Threads API 클라이언트 / OAuth / 토큰 관리 테스트."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.config import settings
from app.threads import errors as E
from app.threads import oauth, token_manager
from app.threads.client import ThreadsClient
from app.utils.crypto import decrypt, encrypt
from tests.mock_threads import MockThreadsAPI


def _client(mock: MockThreadsAPI) -> ThreadsClient:
    return ThreadsClient(access_token="TEST", user_id="9999", client=mock.client())


# --------------------------------------------------------------------------- #
# 클라이언트
# --------------------------------------------------------------------------- #
def test_get_me():
    mock = MockThreadsAPI()
    profile = _client(mock).get_me()
    assert profile["id"] == "9999"
    assert profile["username"] == "tester"


def test_create_and_publish_container():
    mock = MockThreadsAPI()
    c = _client(mock)
    creation_id = c.create_container(text="안녕하세요")
    media_id = c.publish_container(creation_id)
    assert creation_id and media_id
    assert mock.published[0]["creation_id"] == creation_id


def test_link_attachment_is_sent_for_text():
    mock = MockThreadsAPI()
    _client(mock).create_container(text="본문", link_attachment="https://example.com")
    payload = [c for c in mock.calls if c[1].endswith("/9999/threads")][0][2]
    assert payload["media_type"] == "TEXT"
    assert payload["link_attachment"] == "https://example.com"


def test_image_container_uses_image_url():
    mock = MockThreadsAPI()
    _client(mock).create_container(
        text="본문", media_type="IMAGE", image_url="https://example.com/a.jpg"
    )
    payload = [c for c in mock.calls if c[1].endswith("/9999/threads")][0][2]
    assert payload["media_type"] == "IMAGE"
    assert payload["image_url"] == "https://example.com/a.jpg"


def test_api_version_is_configurable():
    """Meta 가 버전을 올려도 환경변수만 바꾸면 되도록 한다."""
    assert settings.graph_url.endswith("/" + settings.threads_api_version)
    c = ThreadsClient(access_token="x", user_id="1", base_url="https://graph.threads.net/v9.9")
    assert c.base_url == "https://graph.threads.net/v9.9"


def test_auth_error_classified():
    mock = MockThreadsAPI(auth_error=True)
    with pytest.raises(E.ThreadsAuthError):
        _client(mock).get_me()


def test_rate_limit_error_classified():
    mock = MockThreadsAPI(rate_limited=True)
    with pytest.raises(E.ThreadsRateLimitError) as exc:
        _client(mock).get_me()
    assert exc.value.retryable is True


def test_server_error_is_transient():
    mock = MockThreadsAPI(fail_publish_times=1, fail_status=503, fail_code=2)
    c = _client(mock)
    creation_id = c.create_container(text="본문")
    with pytest.raises(E.ThreadsTransientError):
        c.publish_container(creation_id)


def test_bad_request_is_permanent():
    mock = MockThreadsAPI()
    with pytest.raises(E.ThreadsPermanentError):
        _client(mock).create_container(text="가" * 600)   # 500자 초과 → code 100


def test_network_error_is_transient():
    def boom(_request):
        raise httpx.ConnectError("network down")

    c = ThreadsClient(
        access_token="x", user_id="1",
        client=httpx.Client(transport=httpx.MockTransport(boom)),
    )
    with pytest.raises(E.ThreadsTransientError):
        c.get_me()


def test_call_records_are_emitted():
    records = []
    mock = MockThreadsAPI()
    c = ThreadsClient(
        access_token="TEST", user_id="9999", client=mock.client(), on_call=records.append
    )
    c.get_me()
    assert len(records) == 1
    assert records[0]["success"] is True
    assert records[0]["action"] == "FETCH"
    assert records[0]["duration_ms"] >= 0


def test_delete_media():
    mock = MockThreadsAPI()
    assert _client(mock).delete_media("5001") is True
    assert "5001" in mock.deleted


def test_publishing_limit_fields():
    mock = MockThreadsAPI(quota_usage=12)
    payload = _client(mock).get_publishing_limit()
    assert payload["data"][0]["quota_usage"] == 12
    assert payload["data"][0]["delete_config"]["quota_total"] == 100


# --------------------------------------------------------------------------- #
# OAuth
# --------------------------------------------------------------------------- #
def test_authorize_url_shape():
    url = oauth.build_authorize_url("state123")
    assert url.startswith(settings.threads_auth_base + "/oauth/authorize?")
    assert "client_id=test-app-id" in url
    assert "response_type=code" in url
    assert "state=state123" in url
    assert "threads_basic" in url


def test_oauth_root_has_no_version():
    """토큰 엔드포인트에는 버전 경로가 붙지 않는다."""
    assert oauth._oauth_root() == settings.threads_graph_base.rstrip("/")


# --------------------------------------------------------------------------- #
# 토큰 관리
# --------------------------------------------------------------------------- #
def test_token_is_encrypted_at_rest(db, account):
    assert account.access_token_enc != "TEST-LONG-LIVED-TOKEN"
    assert decrypt(account.access_token_enc) == "TEST-LONG-LIVED-TOKEN"
    assert token_manager.get_access_token(db) == "TEST-LONG-LIVED-TOKEN"


def test_needs_refresh_near_expiry(db, account):
    assert token_manager.needs_refresh(account) is False
    account.token_expires_at = datetime.now(timezone.utc) + timedelta(days=3)
    db.commit()
    db.refresh(account)
    assert token_manager.needs_refresh(account) is True


def test_refresh_updates_token(db, account, monkeypatch):
    account.token_expires_at = datetime.now(timezone.utc) + timedelta(days=2)
    db.commit()

    monkeypatch.setattr(
        oauth, "refresh_long_lived",
        lambda token: oauth.TokenBundle(access_token="NEW-TOKEN", expires_in=60 * 24 * 3600),
    )
    assert token_manager.refresh_if_needed(db) is True
    db.refresh(account)
    assert decrypt(account.access_token_enc) == "NEW-TOKEN"


def test_refresh_failure_marks_auth_failed(db, account, monkeypatch):
    from app.services.settings_service import get_setting

    def boom(_token):
        raise E.ThreadsAuthError("token expired")

    monkeypatch.setattr(oauth, "refresh_long_lived", boom)
    assert token_manager.refresh_if_needed(db, force=True) is False
    db.refresh(account)
    assert account.auth_failed is True
    assert get_setting(db, "autopost_enabled") is False


def test_bootstrap_from_env_creates_account(db, monkeypatch):
    monkeypatch.setattr(settings, "threads_access_token", "ENV-TOKEN")
    monkeypatch.setattr(settings, "threads_user_id", "12345")
    acc = token_manager.bootstrap_from_env(db)
    assert acc is not None
    assert acc.threads_user_id == "12345"
    assert decrypt(acc.access_token_enc) == "ENV-TOKEN"


def test_no_account_raises_auth_error(db):
    with pytest.raises(E.ThreadsAuthError):
        token_manager.get_access_token(db)


def test_encryption_roundtrip():
    assert decrypt(encrypt("비밀 토큰 123")) == "비밀 토큰 123"
    assert encrypt("") == ""
    assert decrypt("") == ""
