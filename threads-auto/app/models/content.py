"""생성된 스레드 글 1건. Queue/예약/게시결과를 모두 이 테이블이 들고 있다."""
from __future__ import annotations

import uuid as uuid_lib
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime
from app.models.enums import ContentStatus, MediaType


class ContentItem(TimestampMixin, Base):
    __tablename__ = "content_items"
    __table_args__ = (
        Index("ix_content_status_sched", "status", "scheduled_at"),
        Index("ix_content_posted_at", "posted_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    uid: Mapped[str] = mapped_column(
        String(36), unique=True, index=True, default=lambda: str(uuid_lib.uuid4()), nullable=False
    )

    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    category = relationship("Category", back_populates="contents")

    # ---------- 본문 ----------
    topic: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    hashtags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    media_type: Mapped[str] = mapped_column(String(16), default=MediaType.TEXT, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(1024))
    link_url: Mapped[str | None] = mapped_column(String(1024))
    # 사실 확인이 필요한 콘텐츠의 근거 링크
    source_url: Mapped[str | None] = mapped_column(String(1024))

    # ---------- 상태 ----------
    status: Mapped[str] = mapped_column(
        String(20), default=ContentStatus.DRAFT, index=True, nullable=False
    )
    status_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    posted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # POSTING 상태로 잠근 시각. 죽은 잠금 회수에 쓴다.
    locked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    # ---------- 게시 결과 ----------
    threads_media_id: Mapped[str | None] = mapped_column(String(64), index=True)
    threads_creation_id: Mapped[str | None] = mapped_column(String(64))
    permalink: Mapped[str | None] = mapped_column(String(512))
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    last_error_message: Mapped[str | None] = mapped_column(Text)
    deleted_on_threads: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # ---------- 중복검사 ----------
    content_hash: Mapped[str] = mapped_column(String(64), index=True, default="", nullable=False)
    simhash: Mapped[str] = mapped_column(String(20), default="", index=True, nullable=False)
    embedding: Mapped[list | None] = mapped_column(JSON)
    embedding_provider: Mapped[str] = mapped_column(String(32), default="", nullable=False)

    # ---------- 품질/생성 메타 ----------
    quality_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    quality_report: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ai_provider: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    ai_model: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    format_name: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_by: Mapped[str] = mapped_column(String(16), default="auto", nullable=False)  # auto|manual

    logs = relationship(
        "PostLog", back_populates="content", cascade="all, delete-orphan", passive_deletes=True
    )

    # ---------- 편의 ----------
    @property
    def full_text(self) -> str:
        """실제 Threads 에 올라갈 최종 텍스트(본문 + 해시태그)."""
        tags = " ".join(f"#{t.lstrip('#')}" for t in (self.hashtags or []))
        return f"{self.body}\n\n{tags}".strip() if tags else self.body.strip()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ContentItem id={self.id} status={self.status} topic={self.topic!r}>"
