"""선언적 Base, 공통 믹스인, 타임존 안전 DateTime 타입."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import DateTime, TypeDecorator, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import settings

LOCAL_TZ = ZoneInfo(settings.timezone)


class UTCDateTime(TypeDecorator):
    """모든 시각을 UTC 로 통일해서 저장/조회한다.

    SQLite 는 타임존 정보를 버리기 때문에, 어떤 값은 UTC 기준으로 어떤 값은
    로컬 기준으로 저장되면 예약 시각 비교가 조용히 어긋난다.
    이 타입이 DB 경계에서 항상 UTC 로 맞춰 그 문제를 없앤다.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            # 타임존이 없는 값은 설정된 로컬 타임존으로 간주한다.
            value = value.replace(tzinfo=LOCAL_TZ)
        value = value.astimezone(timezone.utc)
        # SQLite 는 aware datetime 을 저장할 수 없으므로 UTC naive 로 넣는다.
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
