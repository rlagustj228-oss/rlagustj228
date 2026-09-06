"""콘텐츠 카테고리. 관리자 페이지에서 추가/삭제할 수 있다."""
from __future__ import annotations

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Category(TimestampMixin, Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # 이 카테고리 전용 프롬프트 지시문(비우면 공통 프롬프트만 사용)
    prompt_hint: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # 소재 힌트. 줄바꿈으로 구분. template 프로바이더가 직접 사용한다.
    topic_seeds: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # 가중치가 클수록 자주 선택된다.
    weight: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    # 카테고리별 하루 게시 제한 (0 = 제한 없음)
    daily_limit: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # 연예/뉴스처럼 사실 확인이 필요한 카테고리는 True.
    # → 자동 게시하지 않고 NEEDS_REVIEW 로 보내 사람이 출처를 확인한 뒤 승인한다.
    requires_source_check: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    contents = relationship("ContentItem", back_populates="category")
