"""런타임 설정 저장소.

.env 값은 "초기값"이고, 관리자 페이지에서 바꾼 값이 DB 에 저장되어 우선한다.
프로그램을 재시작해도 DB 값이 유지된다.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings as env
from app.logging_config import get_logger
from app.models import AppSetting, EventLevel, SystemEvent

logger = get_logger("services.settings")

# key -> (기본값, 타입, 설명)
DEFAULTS: dict[str, tuple[Any, str, str]] = {
    "autopost_enabled": (env.autopost_enabled, "bool", "자동 게시 전체 ON/OFF (긴급 정지 스위치)"),
    "auto_generate_enabled": (True, "bool", "AI 자동 생성으로 큐를 채울지"),
    "daily_post_limit": (env.daily_post_limit, "int", "하루 최대 게시 수"),
    "min_interval_minutes": (env.min_interval_minutes, "int", "게시 간 최소 간격(분)"),
    "post_window_start": (env.post_window_start, "str", "게시 가능 시작 시각 HH:MM"),
    "post_window_end": (env.post_window_end, "str", "게시 가능 종료 시각 HH:MM"),
    "schedule_mode": (env.schedule_mode, "str", "fixed(고정시각) 또는 random(랜덤시각)"),
    "fixed_post_times": (env.fixed_post_times, "str", "고정 모드에서 쓸 시각 목록"),
    "queue_target_size": (env.queue_target_size, "int", "큐에 채워둘 목표 개수"),
    "queue_min_size": (env.queue_min_size, "int", "이 아래로 떨어지면 자동 생성"),
    "max_consecutive_failures": (
        env.max_consecutive_failures, "int", "연속 실패 이 횟수면 자동 중지",
    ),
    "max_publish_retries": (env.max_publish_retries, "int", "게시 1건당 최대 재시도 횟수"),
    "similarity_threshold": (env.similarity_threshold, "float", "이 값 이상이면 중복으로 폐기"),
    "ai_provider": (env.ai_provider, "str", "AI 프로바이더 (template/gemini/groq/openrouter/ollama/openai)"),
    "embedding_provider": (env.embedding_provider, "str", "임베딩 방식 (local/gemini/openai)"),
    # 런타임 상태 (사용자가 직접 바꾸지 않는 값)
    "consecutive_failures": (0, "int", "연속 실패 카운터"),
    "stopped_reason": ("", "str", "자동 중지 사유"),
    "last_planned_date": ("", "str", "마지막으로 스케줄을 계획한 날짜"),
}

READONLY_KEYS = {"consecutive_failures", "stopped_reason", "last_planned_date"}


def _cast(value: str, value_type: str) -> Any:
    if value_type == "bool":
        return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}
    if value_type == "int":
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0
    if value_type == "float":
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0
    if value_type == "json":
        try:
            return json.loads(value)
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
    return value


def _serialize(value: Any, value_type: str) -> str:
    if value_type == "bool":
        return "true" if value else "false"
    if value_type == "json":
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def get_setting(db: Session, key: str, default: Any = None) -> Any:
    row = db.get(AppSetting, key)
    spec = DEFAULTS.get(key)
    value_type = spec[1] if spec else "str"
    if row is None:
        if spec is not None:
            return spec[0]
        return default
    return _cast(row.value, row.value_type or value_type)


def set_setting(db: Session, key: str, value: Any, *, commit: bool = False) -> None:
    spec = DEFAULTS.get(key)
    value_type = spec[1] if spec else ("bool" if isinstance(value, bool) else "str")
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(
            key=key,
            value=_serialize(value, value_type),
            value_type=value_type,
            description=spec[2] if spec else "",
        )
        db.add(row)
    else:
        row.value = _serialize(value, value_type)
        row.value_type = value_type
    db.flush()
    if commit:
        db.commit()


def all_settings(db: Session) -> dict[str, Any]:
    out = {k: v[0] for k, v in DEFAULTS.items()}
    for row in db.execute(select(AppSetting)).scalars().all():
        spec = DEFAULTS.get(row.key)
        out[row.key] = _cast(row.value, row.value_type or (spec[1] if spec else "str"))
    return out


def ensure_defaults(db: Session) -> None:
    """최초 구동 시 기본값을 DB 에 심는다."""
    existing = {r.key for r in db.execute(select(AppSetting)).scalars().all()}
    for key, (default, value_type, desc) in DEFAULTS.items():
        if key in existing:
            continue
        db.add(
            AppSetting(
                key=key,
                value=_serialize(default, value_type),
                value_type=value_type,
                description=desc,
            )
        )
    db.commit()


# --------------------------------------------------------------------------- #
# 운영 이벤트 / 서킷 브레이커
# --------------------------------------------------------------------------- #
def record_event(
    db: Session,
    *,
    level: str = EventLevel.INFO,
    event: str,
    message: str,
    detail: dict | None = None,
    commit: bool = False,
) -> SystemEvent:
    ev = SystemEvent(level=str(level), event=event, message=message[:2000], detail=detail)
    db.add(ev)
    db.flush()
    if commit:
        db.commit()
    log = logger.error if level in (EventLevel.ERROR, EventLevel.CRITICAL) else logger.info
    log("[%s] %s | %s", event, message, detail or {})
    return ev


def is_autopost_enabled(db: Session) -> bool:
    return bool(get_setting(db, "autopost_enabled"))


def emergency_stop(db: Session, reason: str) -> None:
    """긴급 전체 자동게시 OFF."""
    set_setting(db, "autopost_enabled", False)
    set_setting(db, "stopped_reason", reason[:500])
    record_event(
        db, level=EventLevel.CRITICAL, event="AUTOPOST_STOPPED",
        message="자동 게시를 중단했다.", detail={"reason": reason[:500]},
    )
    db.commit()


def resume_autopost(db: Session) -> None:
    set_setting(db, "autopost_enabled", True)
    set_setting(db, "stopped_reason", "")
    set_setting(db, "consecutive_failures", 0)
    record_event(db, event="AUTOPOST_RESUMED", message="자동 게시를 재개했다.")
    db.commit()


def register_failure(db: Session, reason: str) -> int:
    """연속 실패를 누적하고, 임계치를 넘으면 자동 중지한다. 현재 카운트를 돌려준다."""
    count = int(get_setting(db, "consecutive_failures") or 0) + 1
    set_setting(db, "consecutive_failures", count)
    limit = int(get_setting(db, "max_consecutive_failures") or 3)
    if count >= limit:
        emergency_stop(db, f"연속 {count}회 실패: {reason}")
    else:
        db.commit()
    return count


def reset_failures(db: Session) -> None:
    if int(get_setting(db, "consecutive_failures") or 0):
        set_setting(db, "consecutive_failures", 0)
        db.commit()
