"""게시 성공/실패/재시도/한도/인증오류 테스트. 실제 Threads API 는 목으로 대체한다."""
from __future__ import annotations

from datetime import timedelta

import pytest

from app.models import ContentItem, ContentStatus, PostLog, ThreadsAccount
from app.services import publisher
from app.services.settings_service import get_setting, set_setting
from app.threads.client import ThreadsClient
from app.utils.timeutil import now
from tests.mock_threads import MockThreadsAPI

BODY = (
    "요즘 다들 이거 모르고 돈 씀.\n\n"
    "1. 안 쓰는 구독부터 정리한다\n2. 통신 요금제를 점검한다\n\n"
    "다들 어떻게 하고 있는지 궁금하다."
)


def _item(db, status=ContentStatus.SCHEDULED, scheduled_at=None) -> ContentItem:
    item = ContentItem(
        topic="테스트 소재",
        body=BODY,
        hashtags=["절약", "꿀팁"],
        status=status,
        scheduled_at=scheduled_at or (now() - timedelta(minutes=1)),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _client(mock: MockThreadsAPI) -> ThreadsClient:
    return ThreadsClient(access_token="TEST", user_id="9999", client=mock.client())


# --------------------------------------------------------------------------- #
def test_publish_success(db, account):
    mock = MockThreadsAPI()
    item = _item(db)

    result = publisher.publish_item(db, item, client=_client(mock))

    assert result.ok, result.error or result.skipped_reason
    assert item.status == ContentStatus.POSTED
    assert item.threads_media_id
    assert item.permalink.startswith("https://www.threads.net/")
    assert item.posted_at is not None

    # 공식 흐름: 컨테이너 생성 → 발행 → 조회
    actions = [c[1] for c in mock.calls]
    assert any(p.endswith("/9999/threads") for p in actions)
    assert any(p.endswith("/threads_publish") for p in actions)
    assert len(mock.published) == 1

    logs = db.query(PostLog).filter(PostLog.content_id == item.id).all()
    assert any(log.action == "CREATE_CONTAINER" and log.success for log in logs)
    assert any(log.action == "PUBLISH" and log.success for log in logs)


def test_access_token_is_masked_in_logs(db, account):
    mock = MockThreadsAPI()
    item = _item(db)
    publisher.publish_item(db, item, client=_client(mock))

    for log in db.query(PostLog).all():
        dumped = str(log.request_payload)
        assert "TEST-LONG-LIVED-TOKEN" not in dumped
        assert "TEST" not in dumped or "..." in dumped


def test_publish_retries_on_transient_error(db, account):
    """5xx 는 재시도 대상이고, 재시도 시각이 뒤로 밀린다."""
    mock = MockThreadsAPI(fail_publish_times=1, fail_status=500, fail_code=2)
    item = _item(db)

    result = publisher.publish_item(db, item, client=_client(mock))
    assert not result.ok
    assert result.retryable
    assert item.status == ContentStatus.SCHEDULED
    assert item.retry_count == 1
    assert item.scheduled_at > now()

    # 다음 시도는 성공한다
    item.scheduled_at = now() - timedelta(minutes=1)
    db.commit()
    result2 = publisher.publish_item(db, item, client=_client(mock))
    assert result2.ok
    assert item.status == ContentStatus.POSTED


def test_publish_fails_after_max_retries(db, account):
    set_setting(db, "max_publish_retries", 1, commit=True)
    mock = MockThreadsAPI(fail_publish_times=99)
    item = _item(db)

    publisher.publish_item(db, item, client=_client(mock))       # 1회차 → 재시도 예약
    assert item.status == ContentStatus.SCHEDULED
    publisher.publish_item(db, item, client=_client(mock))       # 2회차 → 소진
    assert item.status == ContentStatus.FAILED
    assert item.last_error_message


def test_rate_limit_is_retryable(db, account):
    mock = MockThreadsAPI(rate_limited=True)
    item = _item(db)
    result = publisher.publish_item(db, item, client=_client(mock))
    assert not result.ok
    assert result.retryable
    assert item.status == ContentStatus.SCHEDULED


def test_auth_error_stops_autopost(db, account):
    """인증 실패는 재시도하지 않고 자동 게시를 즉시 중단한다."""
    mock = MockThreadsAPI(auth_error=True)
    item = _item(db)

    result = publisher.publish_item(db, item, client=_client(mock))

    assert not result.ok
    assert not result.retryable
    assert item.status == ContentStatus.FAILED
    assert get_setting(db, "autopost_enabled") is False
    acc = db.query(ThreadsAccount).first()
    assert acc.auth_failed is True


def test_daily_limit_blocks_publishing(db, account):
    set_setting(db, "daily_post_limit", 1, commit=True)
    mock = MockThreadsAPI()

    first = publisher.publish_item(db, _item(db), client=_client(mock))
    assert first.ok

    second = publisher.publish_item(db, _item(db), client=_client(mock))
    assert not second.ok
    assert "한도" in second.skipped_reason
    assert len(mock.published) == 1


def test_category_daily_limit(db, account):
    from app.models import Category

    cat = Category(name="한도테스트", daily_limit=1)
    db.add(cat)
    db.commit()

    mock = MockThreadsAPI()
    a = _item(db)
    a.category_id = cat.id
    db.commit()
    assert publisher.publish_item(db, a, client=_client(mock)).ok

    b = _item(db)
    b.category_id = cat.id
    db.commit()
    result = publisher.publish_item(db, b, client=_client(mock))
    assert not result.ok
    assert "카테고리" in result.skipped_reason


def test_min_interval_blocks_auto_publish_but_not_manual(db, account):
    set_setting(db, "min_interval_minutes", 180, commit=True)
    mock = MockThreadsAPI()
    assert publisher.publish_item(db, _item(db), client=_client(mock)).ok

    auto = publisher.publish_item(db, _item(db), client=_client(mock))
    assert not auto.ok
    assert "최소 간격" in auto.skipped_reason

    manual = publisher.publish_item(db, _item(db), manual=True, client=_client(mock))
    assert manual.ok


def test_autopost_off_blocks_scheduled_but_allows_manual(db, account):
    set_setting(db, "autopost_enabled", False, commit=True)
    mock = MockThreadsAPI()

    auto = publisher.publish_item(db, _item(db), client=_client(mock))
    assert not auto.ok
    assert "자동 게시가 꺼져" in auto.skipped_reason

    manual = publisher.publish_item(db, _item(db), manual=True, client=_client(mock))
    assert manual.ok


def test_consecutive_failures_trigger_emergency_stop(db, account):
    set_setting(db, "max_publish_retries", 0)
    set_setting(db, "max_consecutive_failures", 2, commit=True)
    mock = MockThreadsAPI(fail_publish_times=99)

    publisher.publish_item(db, _item(db), client=_client(mock))
    assert get_setting(db, "autopost_enabled") is True
    publisher.publish_item(db, _item(db), client=_client(mock))

    assert get_setting(db, "autopost_enabled") is False
    assert "연속" in str(get_setting(db, "stopped_reason"))


def test_success_resets_failure_counter(db, account):
    set_setting(db, "consecutive_failures", 2, commit=True)
    mock = MockThreadsAPI()
    assert publisher.publish_item(db, _item(db), client=_client(mock)).ok
    assert int(get_setting(db, "consecutive_failures")) == 0


def test_publish_due_picks_only_due_items(db, account, monkeypatch):
    mock = MockThreadsAPI()
    monkeypatch.setattr(
        "app.threads.token_manager.build_client",
        lambda db_, on_call=None: _client(mock),
    )
    due = _item(db, scheduled_at=now() - timedelta(minutes=5))
    future = _item(db, scheduled_at=now() + timedelta(hours=5))

    results = publisher.publish_due(db)
    assert len(results) == 1 and results[0].ok
    db.refresh(due)
    db.refresh(future)
    assert due.status == ContentStatus.POSTED
    assert future.status == ContentStatus.SCHEDULED


def test_stale_lock_is_released(db, account):
    item = _item(db, status=ContentStatus.POSTING)
    item.locked_at = now() - timedelta(hours=1)
    db.commit()

    assert publisher.release_stale_locks(db) == 1
    db.refresh(item)
    assert item.status == ContentStatus.SCHEDULED


def test_publishing_limit_check(db, account, monkeypatch):
    mock = MockThreadsAPI(quota_usage=7, quota_total=250)
    monkeypatch.setattr(
        "app.threads.token_manager.build_client",
        lambda db_, on_call=None: _client(mock),
    )
    result = publisher.check_publishing_limit(db)
    assert result["ok"]
    assert result["quota_usage"] == 7
    assert result["quota_total"] == 250


def test_delete_post(db, account, monkeypatch):
    mock = MockThreadsAPI()
    monkeypatch.setattr(
        "app.threads.token_manager.build_client",
        lambda db_, on_call=None: _client(mock),
    )
    item = _item(db)
    publisher.publish_item(db, item, client=_client(mock))
    media_id = item.threads_media_id

    result = publisher.delete_post(db, item)
    assert result.ok
    assert media_id in mock.deleted
    assert item.deleted_on_threads is True


def test_replace_post_deletes_then_reposts(db, account, monkeypatch):
    """공식 API 에 수정 기능이 없으므로 삭제 후 재게시로 대체한다."""
    mock = MockThreadsAPI()
    monkeypatch.setattr(
        "app.threads.token_manager.build_client",
        lambda db_, on_call=None: _client(mock),
    )
    item = _item(db)
    publisher.publish_item(db, item, client=_client(mock))
    old_media_id = item.threads_media_id

    new_body = BODY.replace("요즘 다들", "이제는 다들")
    result = publisher.replace_post(db, item, new_body)

    assert result.ok
    assert old_media_id in mock.deleted
    assert item.body == new_body
    assert item.threads_media_id != old_media_id
    assert item.status == ContentStatus.POSTED


def test_edit_is_not_supported_by_official_api():
    from app.threads.errors import ThreadsNotSupportedError

    client = ThreadsClient(access_token="x", user_id="1")
    with pytest.raises(ThreadsNotSupportedError):
        client.edit_media("123", text="새 내용")
    with pytest.raises(ThreadsNotSupportedError):
        client.schedule_post()


def test_no_account_blocks_publishing(db):
    """계정이 연결되지 않았으면 게시를 시도조차 하지 않는다."""
    item = _item(db)
    result = publisher.publish_item(db, item)
    assert not result.ok
    assert "계정" in result.skipped_reason


def test_link_attachment_only_on_text_container(db, account):
    from app.threads.errors import ThreadsPermanentError

    client = _client(MockThreadsAPI())
    with pytest.raises(ThreadsPermanentError):
        client.create_container(
            text="본문", media_type="IMAGE",
            image_url="https://x/y.jpg", link_attachment="https://example.com",
        )
