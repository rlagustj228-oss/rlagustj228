"""예약 시각 계산 및 배정.

두 가지 모드를 지원한다.
  fixed  : 08:30, 12:30, 18:30, 21:30 처럼 고정된 시각에 게시
  random : 08:00~23:00 사이 랜덤 시각. 최소 간격을 지켜서 뽑는다.

계산된 예약 시각은 DB(content_items.scheduled_at)에 저장된다.
따라서 프로그램을 재시작해도 예약이 그대로 살아 있다.
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.logging_config import get_logger
from app.models import ContentItem, ContentStatus
from app.services.settings_service import get_setting, record_event, set_setting
from app.utils.timeutil import combine, day_bounds, now, parse_hhmm

logger = get_logger("services.scheduling")


def _parse_times(raw: str) -> list:
    out = []
    for chunk in (raw or "").replace(" ", "").split(","):
        if not chunk:
            continue
        try:
            out.append(parse_hhmm(chunk))
        except ValueError:
            logger.warning("잘못된 시각 형식이라 건너뛴다: %r", chunk)
    return sorted(out)


def compute_slots(
    db: Session, day: date | None = None, *, rng: random.Random | None = None
) -> list[datetime]:
    """해당 날짜의 게시 예정 시각 목록을 만든다."""
    rng = rng or random
    day = day or now().date()
    limit = int(get_setting(db, "daily_post_limit") or 0)
    if limit <= 0:
        return []

    mode = str(get_setting(db, "schedule_mode") or "fixed").lower()
    min_gap = int(get_setting(db, "min_interval_minutes") or 0)

    if mode == "random":
        try:
            start_t = parse_hhmm(str(get_setting(db, "post_window_start") or "08:00"))
            end_t = parse_hhmm(str(get_setting(db, "post_window_end") or "23:00"))
        except ValueError:
            start_t, end_t = parse_hhmm("08:00"), parse_hhmm("23:00")

        start = combine(day, start_t)
        end = combine(day, end_t)
        if end <= start:
            end = start + timedelta(hours=1)

        total_minutes = int((end - start).total_seconds() // 60)
        # 최소 간격을 지키면서 넣을 수 있는 최대 개수로 잘라낸다.
        if min_gap > 0:
            max_slots = total_minutes // min_gap + 1
            limit = min(limit, max(1, max_slots))

        slots: list[datetime] = []
        for _ in range(limit):
            for _attempt in range(60):
                offset = rng.randint(0, max(0, total_minutes))
                candidate = start + timedelta(minutes=offset)
                if all(abs((candidate - s).total_seconds()) >= min_gap * 60 for s in slots):
                    slots.append(candidate)
                    break
            else:
                break
        return sorted(slots)

    # fixed 모드
    times = _parse_times(str(get_setting(db, "fixed_post_times") or ""))
    slots = [combine(day, t) for t in times][:limit]
    if min_gap > 0:
        filtered: list[datetime] = []
        for s in slots:
            if not filtered or (s - filtered[-1]).total_seconds() >= min_gap * 60:
                filtered.append(s)
        slots = filtered
    return slots


def already_scheduled_times(db: Session, day: date) -> set[datetime]:
    start, end = day_bounds(day)
    rows = db.execute(
        select(ContentItem.scheduled_at).where(
            ContentItem.scheduled_at >= start,
            ContentItem.scheduled_at < end,
            ContentItem.status.in_(
                [ContentStatus.SCHEDULED, ContentStatus.POSTING, ContentStatus.POSTED]
            ),
        )
    ).scalars().all()
    from app.utils.timeutil import as_aware

    return {as_aware(r) for r in rows if r}


def queued_items(db: Session, limit: int) -> list[ContentItem]:
    return list(
        db.execute(
            select(ContentItem)
            .where(ContentItem.status == ContentStatus.QUEUED)
            .order_by(ContentItem.created_at)
            .limit(limit)
        ).scalars().all()
    )


def plan_day(db: Session, day: date | None = None, *, rng: random.Random | None = None) -> dict:
    """빈 슬롯에 큐의 글을 배정한다. 이미 배정된 슬롯은 건드리지 않는다."""
    day = day or now().date()
    slots = compute_slots(db, day, rng=rng)
    if not slots:
        return {"day": str(day), "slots": 0, "assigned": 0, "reason": "게시 슬롯이 없다."}

    taken = already_scheduled_times(db, day)
    current = now()
    # 이미 지난 시각과 이미 배정된 시각은 뺀다. 지금부터 1분 이내도 제외한다.
    free = [s for s in slots if s > current + timedelta(minutes=1) and s not in taken]
    if not free:
        return {
            "day": str(day), "slots": len(slots), "assigned": 0,
            "reason": "남은 슬롯이 없다(이미 배정했거나 시간이 지났다).",
        }

    items = queued_items(db, len(free))
    assigned = 0
    for item, slot in zip(items, free, strict=False):
        item.status = ContentStatus.SCHEDULED
        item.scheduled_at = slot
        item.status_reason = "예약 등록"
        assigned += 1
    if assigned:
        db.commit()
        record_event(
            db, event="SCHEDULE_PLANNED",
            message=f"{day} 예약 {assigned}건 배정",
            detail={"slots": [s.isoformat() for s in free[:assigned]]},
            commit=True,
        )
    logger.info("[예약 계획] %s: 슬롯 %d개 중 %d건 배정 (큐 부족 %d)",
                day, len(slots), assigned, max(0, len(free) - assigned))

    set_setting(db, "last_planned_date", str(day))
    db.commit()
    return {
        "day": str(day),
        "slots": len(slots),
        "free": len(free),
        "assigned": assigned,
        "shortage": max(0, len(free) - assigned),
    }


def plan_upcoming(db: Session, days: int = 2) -> list[dict]:
    """오늘과 내일치를 미리 배정해 자정 전후 공백을 없앤다."""
    out = []
    base = now().date()
    for offset in range(days):
        out.append(plan_day(db, base + timedelta(days=offset)))
    return out


def next_scheduled(db: Session) -> ContentItem | None:
    return db.execute(
        select(ContentItem)
        .where(
            ContentItem.status == ContentStatus.SCHEDULED,
            ContentItem.scheduled_at.is_not(None),
        )
        .order_by(ContentItem.scheduled_at)
        .limit(1)
    ).scalars().first()


def schedule_item(db: Session, item: ContentItem, when: datetime) -> ContentItem:
    """수동 예약 등록."""
    from app.utils.timeutil import TZ

    if when.tzinfo is None:
        when = when.replace(tzinfo=TZ)
    item.scheduled_at = when
    item.status = ContentStatus.SCHEDULED
    item.cancelled_at = None
    item.status_reason = "수동 예약"
    db.commit()
    return item


def cancel_item(db: Session, item: ContentItem, *, reason: str = "사용자 취소") -> ContentItem:
    """예약 취소. 이미 게시된 글은 취소할 수 없다."""
    if item.status == ContentStatus.POSTED:
        raise ValueError("이미 게시된 글은 예약 취소를 할 수 없다. 삭제 기능을 쓴다.")
    item.status = ContentStatus.CANCELLED
    item.cancelled_at = now()
    item.scheduled_at = None
    item.status_reason = reason
    db.commit()
    record_event(db, event="SCHEDULE_CANCELLED", message=f"#{item.id} 예약 취소", commit=True)
    return item


def requeue_item(db: Session, item: ContentItem) -> ContentItem:
    """취소/실패한 글을 다시 큐로 돌린다."""
    item.status = ContentStatus.QUEUED
    item.scheduled_at = None
    item.cancelled_at = None
    item.retry_count = 0
    item.last_error_code = None
    item.last_error_message = None
    item.status_reason = "큐로 복귀"
    db.commit()
    return item
