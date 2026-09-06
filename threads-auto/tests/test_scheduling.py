"""예약 생성 / 취소 / 슬롯 계산 테스트."""
from __future__ import annotations

import random
from datetime import timedelta

import pytest

from app.models import ContentItem, ContentStatus
from app.services import scheduling
from app.services.settings_service import set_setting
from app.utils.timeutil import now


def _queued(db, n=3):
    items = []
    for i in range(n):
        item = ContentItem(topic=f"소재 {i}", body=f"본문 {i}", status=ContentStatus.QUEUED)
        db.add(item)
        items.append(item)
    db.commit()
    return items


def test_fixed_mode_slots(db):
    set_setting(db, "schedule_mode", "fixed")
    set_setting(db, "fixed_post_times", "08:30,12:30,18:30,21:30")
    set_setting(db, "daily_post_limit", 4)
    set_setting(db, "min_interval_minutes", 0, commit=True)

    slots = scheduling.compute_slots(db, now().date())
    assert len(slots) == 4
    assert [s.strftime("%H:%M") for s in slots] == ["08:30", "12:30", "18:30", "21:30"]


def test_fixed_mode_respects_daily_limit(db):
    set_setting(db, "schedule_mode", "fixed")
    set_setting(db, "fixed_post_times", "08:30,12:30,18:30,21:30")
    set_setting(db, "daily_post_limit", 2, commit=True)
    assert len(scheduling.compute_slots(db, now().date())) == 2


def test_fixed_mode_applies_min_interval(db):
    set_setting(db, "schedule_mode", "fixed")
    set_setting(db, "fixed_post_times", "08:00,08:30,09:00,18:00")
    set_setting(db, "daily_post_limit", 4)
    set_setting(db, "min_interval_minutes", 120, commit=True)
    slots = scheduling.compute_slots(db, now().date())
    assert [s.strftime("%H:%M") for s in slots] == ["08:00", "18:00"]


def test_random_mode_respects_window_and_gap(db):
    set_setting(db, "schedule_mode", "random")
    set_setting(db, "post_window_start", "08:00")
    set_setting(db, "post_window_end", "23:00")
    set_setting(db, "daily_post_limit", 5)
    set_setting(db, "min_interval_minutes", 120, commit=True)

    slots = scheduling.compute_slots(db, now().date(), rng=random.Random(7))
    assert 1 <= len(slots) <= 5
    for s in slots:
        assert 8 <= s.hour <= 23
    for a, b in zip(slots, slots[1:], strict=False):
        assert (b - a).total_seconds() >= 120 * 60


def test_plan_day_assigns_queued_items(db):
    set_setting(db, "schedule_mode", "fixed")
    set_setting(db, "fixed_post_times", "08:30,12:30,18:30")
    set_setting(db, "daily_post_limit", 3)
    set_setting(db, "min_interval_minutes", 0, commit=True)
    _queued(db, 3)

    tomorrow = now().date() + timedelta(days=1)
    result = scheduling.plan_day(db, tomorrow)
    assert result["assigned"] == 3
    scheduled = db.query(ContentItem).filter(
        ContentItem.status == ContentStatus.SCHEDULED
    ).all()
    assert len(scheduled) == 3
    assert all(s.scheduled_at is not None for s in scheduled)


def test_plan_day_is_idempotent(db):
    set_setting(db, "schedule_mode", "fixed")
    set_setting(db, "fixed_post_times", "08:30,12:30")
    set_setting(db, "daily_post_limit", 2)
    set_setting(db, "min_interval_minutes", 0, commit=True)
    _queued(db, 4)

    tomorrow = now().date() + timedelta(days=1)
    first = scheduling.plan_day(db, tomorrow)
    second = scheduling.plan_day(db, tomorrow)
    assert first["assigned"] == 2
    assert second["assigned"] == 0        # 같은 슬롯에 두 번 넣지 않는다


def test_schedule_and_cancel(db):
    item = _queued(db, 1)[0]
    when = now() + timedelta(hours=3)
    scheduling.schedule_item(db, item, when)
    assert item.status == ContentStatus.SCHEDULED
    assert item.scheduled_at is not None

    scheduling.cancel_item(db, item)
    assert item.status == ContentStatus.CANCELLED
    assert item.scheduled_at is None
    assert item.cancelled_at is not None


def test_cannot_cancel_posted_item(db):
    item = _queued(db, 1)[0]
    item.status = ContentStatus.POSTED
    db.commit()
    with pytest.raises(ValueError):
        scheduling.cancel_item(db, item)


def test_requeue_resets_error_state(db):
    item = _queued(db, 1)[0]
    item.status = ContentStatus.FAILED
    item.retry_count = 3
    item.last_error_code = "500"
    db.commit()

    scheduling.requeue_item(db, item)
    assert item.status == ContentStatus.QUEUED
    assert item.retry_count == 0
    assert item.last_error_code is None


def test_schedule_survives_restart(db):
    """예약은 DB 에 저장되므로 프로세스를 다시 만들어도 남아 있어야 한다."""
    from app.database import SessionLocal

    item = _queued(db, 1)[0]
    scheduling.schedule_item(db, item, now() + timedelta(hours=5))
    item_id = item.id
    db.close()

    fresh = SessionLocal()
    try:
        again = fresh.get(ContentItem, item_id)
        assert again.status == ContentStatus.SCHEDULED
        assert again.scheduled_at is not None
        assert scheduling.next_scheduled(fresh).id == item_id
    finally:
        fresh.close()
