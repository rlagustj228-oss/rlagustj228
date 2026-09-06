"""스케줄러 잡 테스트. 실제 tick 이 예약글을 게시하는지까지 확인한다."""
from __future__ import annotations

from datetime import timedelta

from app.models import ContentItem, ContentStatus, SystemEvent
from app.scheduler import jobs
from app.services.settings_service import get_setting, set_setting
from app.threads.client import ThreadsClient
from app.utils.timeutil import now
from tests.mock_threads import MockThreadsAPI


def _scheduled(db, when=None) -> ContentItem:
    item = ContentItem(
        topic="예약 소재",
        body="본문이다.\n\n다들 어떻게 생각할까?",
        status=ContentStatus.SCHEDULED,
        scheduled_at=when or (now() - timedelta(minutes=1)),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _patch_client(monkeypatch, mock: MockThreadsAPI) -> None:
    monkeypatch.setattr(
        "app.threads.token_manager.build_client",
        lambda db_, on_call=None: ThreadsClient(
            access_token="TEST", user_id="9999", client=mock.client(), on_call=on_call
        ),
    )


def test_tick_publishes_due_item(db, account, monkeypatch):
    mock = MockThreadsAPI()
    _patch_client(monkeypatch, mock)
    item = _scheduled(db)

    jobs.tick_publish()

    db.expire_all()
    refreshed = db.get(ContentItem, item.id)
    assert refreshed.status == ContentStatus.POSTED
    assert len(mock.published) == 1


def test_tick_does_nothing_when_autopost_off(db, account, monkeypatch):
    set_setting(db, "autopost_enabled", False, commit=True)
    mock = MockThreadsAPI()
    _patch_client(monkeypatch, mock)
    item = _scheduled(db)

    jobs.tick_publish()

    db.expire_all()
    assert db.get(ContentItem, item.id).status == ContentStatus.SCHEDULED
    assert mock.published == []


def test_tick_skips_future_items(db, account, monkeypatch):
    mock = MockThreadsAPI()
    _patch_client(monkeypatch, mock)
    item = _scheduled(db, when=now() + timedelta(hours=3))

    jobs.tick_publish()

    db.expire_all()
    assert db.get(ContentItem, item.id).status == ContentStatus.SCHEDULED


def test_missed_schedule_is_published_after_restart(db, account, monkeypatch):
    """프로그램이 꺼져 있는 동안 지나간 예약도 다시 켜면 게시된다."""
    mock = MockThreadsAPI()
    _patch_client(monkeypatch, mock)
    item = _scheduled(db, when=now() - timedelta(hours=6))

    jobs.tick_publish()

    db.expire_all()
    assert db.get(ContentItem, item.id).status == ContentStatus.POSTED


def test_refill_queue_job(db):
    set_setting(db, "queue_min_size", 3)
    set_setting(db, "queue_target_size", 4, commit=True)

    jobs.refill_queue()

    db.expire_all()
    count = db.query(ContentItem).filter(
        ContentItem.status.in_([ContentStatus.QUEUED, ContentStatus.NEEDS_REVIEW])
    ).count()
    assert count >= 1


def test_refill_queue_respects_toggle(db):
    set_setting(db, "auto_generate_enabled", False, commit=True)
    jobs.refill_queue()
    db.expire_all()
    assert db.query(ContentItem).count() == 0


def test_plan_schedule_job_assigns(db):
    set_setting(db, "schedule_mode", "fixed")
    set_setting(db, "fixed_post_times", "08:30,12:30,18:30,21:30")
    set_setting(db, "daily_post_limit", 4)
    set_setting(db, "min_interval_minutes", 0, commit=True)
    for i in range(3):
        db.add(ContentItem(topic=f"t{i}", body=f"본문 {i}", status=ContentStatus.QUEUED))
    db.commit()

    jobs.plan_schedule()

    db.expire_all()
    assert db.query(ContentItem).filter(
        ContentItem.status == ContentStatus.SCHEDULED
    ).count() >= 1


def test_housekeeping_releases_stale_lock(db):
    item = ContentItem(
        topic="t", body="본문", status=ContentStatus.POSTING,
        locked_at=now() - timedelta(hours=2),
    )
    db.add(item)
    db.commit()

    jobs.housekeeping()

    db.expire_all()
    assert db.get(ContentItem, item.id).status == ContentStatus.SCHEDULED


def test_job_failure_is_logged_not_raised(db, monkeypatch):
    """잡 하나가 죽어도 스케줄러 전체가 멈추면 안 된다."""
    def boom(_db):
        raise RuntimeError("의도된 실패")

    monkeypatch.setattr("app.services.publisher.release_stale_locks", boom)
    jobs.housekeeping()      # 예외가 밖으로 나오면 안 된다

    db.expire_all()
    events = db.query(SystemEvent).filter(SystemEvent.event == "JOB_FAILED").all()
    assert events


def test_scheduler_disabled_in_tests():
    from app.scheduler.manager import start_scheduler

    assert start_scheduler() is None
    assert get_setting is not None
