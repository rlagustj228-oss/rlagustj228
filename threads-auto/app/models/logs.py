"""로그 테이블. 요구사항 12번 항목을 전부 담는다."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime


class PostLog(TimestampMixin, Base):
    """Threads API 요청 1회 = 로그 1행."""

    __tablename__ = "post_logs"
    __table_args__ = (Index("ix_postlog_content_created", "content_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int | None] = mapped_column(
        ForeignKey("content_items.id", ondelete="CASCADE"), index=True
    )
    content = relationship("ContentItem", back_populates="logs")

    action: Mapped[str] = mapped_column(String(32), nullable=False)   # PostAction
    success: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    request_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    response_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    http_status: Mapped[int | None] = mapped_column(Integer)
    endpoint: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    # 액세스 토큰은 절대 남기지 않는다(마스킹 후 저장).
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_body: Mapped[str | None] = mapped_column(Text)

    threads_media_id: Mapped[str | None] = mapped_column(String(64))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_subcode: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class AIGenerationLog(TimestampMixin, Base):
    """AI 생성 시도 기록. 비용/쿼터 추적에도 쓴다."""

    __tablename__ = "ai_generation_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int | None] = mapped_column(
        ForeignKey("content_items.id", ondelete="SET NULL"), index=True
    )
    category_name: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    provider: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    model: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    prompt_preview: Mapped[str] = mapped_column(Text, default="", nullable=False)
    output_text: Mapped[str] = mapped_column(Text, default="", nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    success: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rejected_reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    similarity_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)


class SystemEvent(TimestampMixin, Base):
    """자동 중지/재개, 인증 실패, 서킷 브레이커 발동 등 운영 이벤트."""

    __tablename__ = "system_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str] = mapped_column(String(16), default="INFO", index=True, nullable=False)
    event: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSON)
