"""Threads 계정 및 액세스 토큰. 토큰은 암호화해서 저장한다."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UTCDateTime


class ThreadsAccount(TimestampMixin, Base):
    """단일 계정 운영을 전제로 하되, 여러 행을 둘 수 있게 설계했다."""

    __tablename__ = "threads_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    threads_user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    profile_picture_url: Mapped[str | None] = mapped_column(String(1024))

    # Fernet 유사 방식으로 암호화된 장기 액세스 토큰
    access_token_enc: Mapped[str] = mapped_column(Text, nullable=False)
    token_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    scopes: Mapped[str] = mapped_column(String(512), default="", nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # 인증 실패가 감지되면 True → 자동 게시가 즉시 중단된다.
    auth_failed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auth_failed_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # 마지막으로 확인한 게시 쿼터
    quota_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quota_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quota_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
