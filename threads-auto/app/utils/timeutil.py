"""타임존 유틸. 내부 계산은 항상 aware datetime 으로 한다."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import settings

TZ = ZoneInfo(settings.timezone)
UTC = ZoneInfo("UTC")


def now() -> datetime:
    """설정된 타임존 기준 현재 시각."""
    return datetime.now(TZ)


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_aware(dt: datetime | None) -> datetime | None:
    """DB 에서 읽은 시각을 표시용 로컬 타임존으로 바꾼다.

    모델의 UTCDateTime 타입이 항상 UTC aware 로 돌려주므로 여기서는 변환만 한다.
    혹시 naive 가 들어오면 UTC 로 간주한다(DB 저장 규약이 UTC 이기 때문).
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(TZ)


def parse_hhmm(value: str) -> time:
    """'08:30' → time(8, 30). 잘못된 값이면 ValueError."""
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"HH:MM 형식이 아니다: {value!r}")
    hh, mm = int(parts[0]), int(parts[1])
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise ValueError(f"시각 범위를 벗어났다: {value!r}")
    return time(hour=hh, minute=mm)


def combine(day: date, t: time) -> datetime:
    return datetime.combine(day, t, tzinfo=TZ)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """해당 날짜의 [00:00, 다음날 00:00)."""
    start = combine(day, time(0, 0))
    return start, start + timedelta(days=1)


def week_start(day: date) -> date:
    """월요일 기준 주 시작일."""
    return day - timedelta(days=day.weekday())


def fmt(dt: datetime | None) -> str:
    dt = as_aware(dt)
    return dt.strftime("%Y-%m-%d %H:%M") if dt else "-"
