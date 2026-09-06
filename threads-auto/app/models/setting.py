"""런타임 설정 key-value. 관리자 페이지에서 바꾸면 즉시 반영된다."""
from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class AppSetting(TimestampMixin, Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    value_type: Mapped[str] = mapped_column(String(16), default="str", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)


class PromptTemplate(TimestampMixin, Base):
    """AI 프롬프트. DB 에서 바로 수정할 수 있어야 한다는 요구사항 반영."""

    __tablename__ = "prompt_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    user_prompt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_active: Mapped[str] = mapped_column(String(8), default="Y", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)


class BannedWord(TimestampMixin, Base):
    """금칙어. 관리자 페이지에서 추가/삭제한다."""

    __tablename__ = "banned_words"

    id: Mapped[int] = mapped_column(primary_key=True)
    word: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="block", nullable=False)  # block|warn
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
