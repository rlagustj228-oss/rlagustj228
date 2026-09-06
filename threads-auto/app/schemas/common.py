"""API 요청/응답 스키마."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Message(BaseModel):
    ok: bool = True
    message: str = ""
    detail: dict[str, Any] | None = None


# --------------------------------------------------------------------------- #
# 인증
# --------------------------------------------------------------------------- #
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    ok: bool = True
    username: str
    csrf_token: str


# --------------------------------------------------------------------------- #
# 콘텐츠
# --------------------------------------------------------------------------- #
class ContentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    uid: str
    topic: str
    body: str
    hashtags: list[str] = []
    status: str
    status_reason: str = ""
    category_id: int | None = None
    category_name: str = ""
    media_type: str = "TEXT"
    image_url: str | None = None
    link_url: str | None = None
    source_url: str | None = None
    scheduled_at: datetime | None = None
    posted_at: datetime | None = None
    threads_media_id: str | None = None
    permalink: str | None = None
    retry_count: int = 0
    last_error_code: str | None = None
    last_error_message: str | None = None
    quality_score: float = 0.0
    ai_provider: str = ""
    ai_model: str = ""
    format_name: str = ""
    created_by: str = "auto"
    deleted_on_threads: bool = False
    created_at: datetime


class ContentListOut(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ContentOut]


class ContentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=500)
    topic: str = ""
    hashtags: list[str] = []
    category_id: int | None = None
    media_type: str = "TEXT"
    image_url: str | None = None
    link_url: str | None = None
    source_url: str | None = None

    @field_validator("hashtags")
    @classmethod
    def _clean_tags(cls, v: list[str]) -> list[str]:
        return [t.strip().lstrip("#") for t in v if t and t.strip()][:5]


class ContentUpdate(BaseModel):
    body: str | None = Field(default=None, max_length=500)
    topic: str | None = None
    hashtags: list[str] | None = None
    category_id: int | None = None
    image_url: str | None = None
    link_url: str | None = None
    source_url: str | None = None


class GenerateRequest(BaseModel):
    category_id: int | None = None
    count: int = Field(default=1, ge=1, le=20)


class ScheduleRequest(BaseModel):
    scheduled_at: datetime


# --------------------------------------------------------------------------- #
# 카테고리 / 금칙어 / 프롬프트
# --------------------------------------------------------------------------- #
class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str = ""
    prompt_hint: str = ""
    topic_seeds: str = ""
    weight: int = 10
    daily_limit: int = 0
    requires_source_check: bool = False
    is_active: bool = True


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = ""
    prompt_hint: str = ""
    topic_seeds: str = ""
    weight: int = Field(default=10, ge=1, le=100)
    daily_limit: int = Field(default=0, ge=0, le=100)
    requires_source_check: bool = False
    is_active: bool = True


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    description: str | None = None
    prompt_hint: str | None = None
    topic_seeds: str | None = None
    weight: int | None = Field(default=None, ge=1, le=100)
    daily_limit: int | None = Field(default=None, ge=0, le=100)
    requires_source_check: bool | None = None
    is_active: bool | None = None


class BannedWordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    word: str
    severity: str = "block"
    note: str = ""


class BannedWordCreate(BaseModel):
    word: str = Field(min_length=1, max_length=128)
    severity: str = "block"
    note: str = ""


class PromptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    system_prompt: str
    user_prompt: str
    description: str = ""


class PromptUpdate(BaseModel):
    system_prompt: str = Field(min_length=10)
    user_prompt: str = Field(min_length=10)


# --------------------------------------------------------------------------- #
# 설정 / 대시보드
# --------------------------------------------------------------------------- #
class SettingsUpdate(BaseModel):
    autopost_enabled: bool | None = None
    auto_generate_enabled: bool | None = None
    daily_post_limit: int | None = Field(default=None, ge=0, le=50)
    min_interval_minutes: int | None = Field(default=None, ge=0, le=1440)
    post_window_start: str | None = None
    post_window_end: str | None = None
    schedule_mode: str | None = None
    fixed_post_times: str | None = None
    queue_target_size: int | None = Field(default=None, ge=0, le=500)
    queue_min_size: int | None = Field(default=None, ge=0, le=500)
    max_consecutive_failures: int | None = Field(default=None, ge=1, le=50)
    max_publish_retries: int | None = Field(default=None, ge=0, le=10)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    ai_provider: str | None = None
    embedding_provider: str | None = None

    @field_validator("schedule_mode")
    @classmethod
    def _mode(cls, v: str | None) -> str | None:
        if v is not None and v not in {"fixed", "random"}:
            raise ValueError("schedule_mode 는 fixed 또는 random 이어야 한다.")
        return v


class StopRequest(BaseModel):
    reason: str = "관리자 수동 중지"


class DashboardOut(BaseModel):
    today_posted: int
    week_posted: int
    queued: int
    scheduled: int
    needs_review: int
    failed: int
    daily_limit: int
    autopost_enabled: bool
    stopped_reason: str = ""
    consecutive_failures: int = 0
    last_posted_at: datetime | None = None
    next_scheduled_at: datetime | None = None
    next_scheduled_topic: str = ""
    api_status: dict[str, Any] = {}
    ai_status: dict[str, Any] = {}
    scheduler_jobs: list[dict[str, Any]] = []
