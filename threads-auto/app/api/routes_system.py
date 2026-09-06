"""대시보드 / 설정 / 로그 / 안전장치 / Threads OAuth."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.providers import build_provider
from app.api.deps import get_current_admin, require_admin_csrf
from app.config import settings
from app.database import get_db
from app.logging_config import get_logger
from app.models import (
    AdminUser,
    AIGenerationLog,
    ContentItem,
    ContentStatus,
    PostLog,
    SystemEvent,
)
from app.scheduler.manager import job_status
from app.schemas.common import DashboardOut, Message, SettingsUpdate, StopRequest
from app.services import publisher, scheduling
from app.services.settings_service import (
    DEFAULTS,
    READONLY_KEYS,
    all_settings,
    emergency_stop,
    get_setting,
    record_event,
    resume_autopost,
    set_setting,
)
from app.threads import errors as E
from app.threads import oauth, token_manager
from app.utils.crypto import random_token
from app.utils.timeutil import as_aware, day_bounds, now, week_start

logger = get_logger("api.system")
router = APIRouter(tags=["system"])

# OAuth state 저장(프로세스 메모리). 재시작하면 다시 시작하면 된다.
_oauth_states: dict[str, float] = {}
STATE_TTL_SECONDS = 600


# --------------------------------------------------------------------------- #
# 대시보드
# --------------------------------------------------------------------------- #
@router.get("/api/dashboard", response_model=DashboardOut)
def dashboard(
    db: Session = Depends(get_db), _: AdminUser = Depends(get_current_admin)
) -> DashboardOut:
    today = now().date()
    day_start, day_end = day_bounds(today)
    week_start_dt, _ = day_bounds(week_start(today))

    def count_status(*statuses: str) -> int:
        return int(
            db.execute(
                select(func.count(ContentItem.id)).where(ContentItem.status.in_(statuses))
            ).scalar_one()
        )

    today_posted = int(
        db.execute(
            select(func.count(ContentItem.id)).where(
                ContentItem.status == ContentStatus.POSTED,
                ContentItem.posted_at >= day_start,
                ContentItem.posted_at < day_end,
            )
        ).scalar_one()
    )
    week_posted = int(
        db.execute(
            select(func.count(ContentItem.id)).where(
                ContentItem.status == ContentStatus.POSTED,
                ContentItem.posted_at >= week_start_dt,
            )
        ).scalar_one()
    )

    nxt = scheduling.next_scheduled(db)
    account = token_manager.get_account(db)

    api_status: dict = {"connected": False}
    if account:
        expires = as_aware(account.token_expires_at)
        api_status = {
            "connected": not account.auth_failed,
            "username": account.username,
            "user_id": account.threads_user_id,
            "auth_failed": account.auth_failed,
            "auth_failed_reason": account.auth_failed_reason,
            "token_expires_at": expires.isoformat() if expires else None,
            "token_days_left": (expires - now()).days if expires else None,
            "quota_used": account.quota_used,
            "quota_total": account.quota_total,
            "quota_checked_at": (
                as_aware(account.quota_checked_at).isoformat()
                if account.quota_checked_at else None
            ),
        }

    provider_name = str(get_setting(db, "ai_provider") or settings.ai_provider)
    try:
        provider = build_provider(provider_name)
        healthy, msg = provider.health()
        ai_status = {**provider.describe(), "healthy": healthy, "message": msg}
    except Exception as exc:
        ai_status = {"provider": provider_name, "healthy": False, "message": str(exc)}
    ai_status["embedding_provider"] = str(get_setting(db, "embedding_provider") or "local")
    ai_status["today_ai_calls"] = int(
        db.execute(
            select(func.count(AIGenerationLog.id)).where(
                AIGenerationLog.created_at >= day_start, AIGenerationLog.created_at < day_end
            )
        ).scalar_one()
    )
    ai_status["daily_call_limit"] = settings.ai_daily_call_limit
    ai_status["cost_warning"] = (
        "유료 API 를 쓰는 설정이다. 요금이 발생할 수 있다."
        if ai_status.get("is_paid") or ai_status["embedding_provider"] == "openai"
        else "무료 구성이다. 외부 API 요금이 발생하지 않는다."
    )

    return DashboardOut(
        today_posted=today_posted,
        week_posted=week_posted,
        queued=count_status(ContentStatus.QUEUED),
        scheduled=count_status(ContentStatus.SCHEDULED, ContentStatus.POSTING),
        needs_review=count_status(ContentStatus.NEEDS_REVIEW),
        failed=count_status(ContentStatus.FAILED),
        daily_limit=int(get_setting(db, "daily_post_limit") or 0),
        autopost_enabled=bool(get_setting(db, "autopost_enabled")),
        stopped_reason=str(get_setting(db, "stopped_reason") or ""),
        consecutive_failures=int(get_setting(db, "consecutive_failures") or 0),
        last_posted_at=publisher.last_posted_at(db),
        next_scheduled_at=as_aware(nxt.scheduled_at) if nxt else None,
        next_scheduled_topic=nxt.topic if nxt else "",
        api_status=api_status,
        ai_status=ai_status,
        scheduler_jobs=job_status(),
    )


# --------------------------------------------------------------------------- #
# 설정
# --------------------------------------------------------------------------- #
@router.get("/api/settings")
def read_settings(
    db: Session = Depends(get_db), _: AdminUser = Depends(get_current_admin)
) -> dict:
    values = all_settings(db)
    return {
        "values": values,
        "meta": {
            k: {"type": v[1], "description": v[2], "readonly": k in READONLY_KEYS}
            for k, v in DEFAULTS.items()
        },
    }


@router.put("/api/settings", response_model=Message)
def update_settings(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    changed = {}
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is None or key in READONLY_KEYS:
            continue
        set_setting(db, key, value)
        changed[key] = value
    if "autopost_enabled" in changed and changed["autopost_enabled"]:
        set_setting(db, "stopped_reason", "")
        set_setting(db, "consecutive_failures", 0)
    db.commit()
    record_event(
        db, event="SETTINGS_UPDATED", message="설정을 변경했다.", detail=changed, commit=True
    )
    return Message(message=f"{len(changed)}개 설정을 저장했다.", detail=changed)


@router.post("/api/system/stop", response_model=Message)
def stop_autopost(
    payload: StopRequest,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    """긴급 전체 자동게시 OFF."""
    emergency_stop(db, payload.reason)
    return Message(message="자동 게시를 중단했다.")


@router.post("/api/system/resume", response_model=Message)
def resume(
    db: Session = Depends(get_db), _: AdminUser = Depends(require_admin_csrf)
) -> Message:
    resume_autopost(db)
    return Message(message="자동 게시를 재개했다.")


@router.post("/api/system/check-quota", response_model=Message)
def check_quota(
    db: Session = Depends(get_db), _: AdminUser = Depends(require_admin_csrf)
) -> Message:
    result = publisher.check_publishing_limit(db)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "쿼터 조회 실패"))
    return Message(
        message=f"게시 쿼터 {result['quota_usage']}/{result['quota_total']}", detail=result
    )


@router.post("/api/system/test-ai", response_model=Message)
def test_ai(
    db: Session = Depends(get_db), _: AdminUser = Depends(require_admin_csrf)
) -> Message:
    """현재 AI 설정이 실제로 동작하는지 1회 호출해 확인한다."""
    from app.ai.generator import ContentGenerator

    try:
        gen = ContentGenerator(db, provider=build_provider(str(get_setting(db, "ai_provider"))))
        draft = gen.generate()
        db.commit()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Message(
        message=f"{draft.provider}/{draft.model} 정상 동작",
        detail={"topic": draft.topic, "preview": draft.body[:200], "is_paid": draft.is_paid},
    )


# --------------------------------------------------------------------------- #
# 로그
# --------------------------------------------------------------------------- #
@router.get("/api/logs/posts")
def post_logs(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
    content_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=300),
) -> list[dict]:
    stmt = select(PostLog).order_by(PostLog.id.desc()).limit(limit)
    if content_id:
        stmt = stmt.where(PostLog.content_id == content_id)
    rows = db.execute(stmt).scalars().all()
    return [
        {
            "id": r.id,
            "content_id": r.content_id,
            "action": r.action,
            "success": r.success,
            "http_status": r.http_status,
            "endpoint": r.endpoint,
            "duration_ms": r.duration_ms,
            "threads_media_id": r.threads_media_id,
            "error_code": r.error_code,
            "error_message": r.error_message,
            "retry_count": r.retry_count,
            "request_at": as_aware(r.request_at).isoformat() if r.request_at else None,
            "response_body": (r.response_body or "")[:500],
        }
        for r in rows
    ]


@router.get("/api/logs/ai")
def ai_logs(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
    limit: int = Query(default=50, ge=1, le=300),
) -> list[dict]:
    rows = db.execute(
        select(AIGenerationLog).order_by(AIGenerationLog.id.desc()).limit(limit)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "content_id": r.content_id,
            "category": r.category_name,
            "provider": r.provider,
            "model": r.model,
            "is_paid": r.is_paid,
            "success": r.success,
            "rejected_reason": r.rejected_reason,
            "similarity": r.similarity_score,
            "duration_ms": r.duration_ms,
            "error_message": r.error_message,
            "created_at": as_aware(r.created_at).isoformat() if r.created_at else None,
            "output_preview": (r.output_text or "")[:300],
        }
        for r in rows
    ]


@router.get("/api/logs/events")
def event_logs(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
    limit: int = Query(default=80, ge=1, le=300),
) -> list[dict]:
    rows = db.execute(
        select(SystemEvent).order_by(SystemEvent.id.desc()).limit(limit)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "level": r.level,
            "event": r.event,
            "message": r.message,
            "detail": r.detail,
            "created_at": as_aware(r.created_at).isoformat() if r.created_at else None,
        }
        for r in rows
    ]


# --------------------------------------------------------------------------- #
# Threads OAuth
# --------------------------------------------------------------------------- #
@router.get("/oauth/threads/start")
def oauth_start(_: AdminUser = Depends(get_current_admin)) -> RedirectResponse:
    if not (settings.threads_app_id and settings.threads_app_secret):
        raise HTTPException(
            status_code=400,
            detail="THREADS_APP_ID / THREADS_APP_SECRET 를 .env 에 먼저 설정한다.",
        )
    import time

    state = random_token(16)
    # 만료된 state 정리
    cutoff = time.time() - STATE_TTL_SECONDS
    for k in [k for k, v in _oauth_states.items() if v < cutoff]:
        _oauth_states.pop(k, None)
    _oauth_states[state] = time.time()
    return RedirectResponse(oauth.build_authorize_url(state), status_code=302)


@router.get("/oauth/threads/callback")
def oauth_callback(
    request: Request,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> RedirectResponse:
    import time

    params = request.query_params
    if params.get("error"):
        detail = params.get("error_description") or params.get("error")
        return RedirectResponse(f"/settings?oauth_error={detail}", status_code=302)

    state = params.get("state", "")
    issued = _oauth_states.pop(state, None)
    if issued is None or time.time() - issued > STATE_TTL_SECONDS:
        return RedirectResponse(
            "/settings?oauth_error=state 값이 유효하지 않다(CSRF 방지). 다시 시도한다.",
            status_code=302,
        )

    code = params.get("code", "")
    if not code:
        return RedirectResponse("/settings?oauth_error=인가 코드가 없다.", status_code=302)

    try:
        short = oauth.exchange_code_for_short_token(code)
        long_token = oauth.exchange_for_long_lived(short.access_token)
        from app.threads.client import ThreadsClient

        with ThreadsClient(access_token=long_token.access_token) as client:
            profile = client.get_me()
        long_token.user_id = short.user_id
        token_manager.save_long_lived_token(db, long_token, profile=profile)
    except E.ThreadsError as exc:
        logger.error("OAuth 실패: %s", exc)
        return RedirectResponse(f"/settings?oauth_error={exc.message}", status_code=302)

    record_event(db, event="THREADS_CONNECTED", message="Threads 계정을 연결했다.", commit=True)
    return RedirectResponse("/settings?oauth_ok=1", status_code=302)


@router.post("/api/threads/refresh-token", response_model=Message)
def refresh_token(
    db: Session = Depends(get_db), _: AdminUser = Depends(require_admin_csrf)
) -> Message:
    if token_manager.refresh_if_needed(db, force=True):
        acc = token_manager.get_account(db)
        return Message(
            message="토큰을 갱신했다.",
            detail={
                "expires_at": (
                    as_aware(acc.token_expires_at).isoformat()
                    if acc and acc.token_expires_at else None
                )
            },
        )
    raise HTTPException(status_code=400, detail="토큰 갱신에 실패했다. 로그를 확인한다.")


@router.post("/api/threads/verify", response_model=Message)
def verify_connection(
    db: Session = Depends(get_db), _: AdminUser = Depends(require_admin_csrf)
) -> Message:
    """저장된 토큰으로 /me 를 호출해 연결 상태를 확인한다."""
    try:
        with token_manager.build_client(db) as client:
            profile = client.get_me()
    except E.ThreadsAuthError as exc:
        token_manager.mark_auth_failed(db, exc.message)
        raise HTTPException(status_code=401, detail=exc.message) from exc
    except E.ThreadsError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    return Message(message=f"연결 정상: @{profile.get('username', '')}", detail=profile)


@router.post("/api/threads/disconnect", response_model=Message)
def disconnect(
    db: Session = Depends(get_db), _: AdminUser = Depends(require_admin_csrf)
) -> Message:
    acc = token_manager.get_account(db)
    if acc is None:
        raise HTTPException(status_code=404, detail="연결된 계정이 없다.")
    db.delete(acc)
    set_setting(db, "autopost_enabled", False)
    db.commit()
    record_event(
        db, event="THREADS_DISCONNECTED", message="Threads 연결을 해제하고 자동 게시를 껐다.",
        commit=True,
    )
    return Message(message="연결을 해제했다.")


# --------------------------------------------------------------------------- #
# 헬스체크 (인증 불필요 — 클라우드 헬스체크용)
# --------------------------------------------------------------------------- #
@router.get("/healthz")
def healthz(db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(select(func.count(ContentItem.id)))
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "db": db_ok,
        "scheduler": bool(job_status()),
        "version": settings.threads_api_version,
        "time": now().isoformat(),
    }


@router.get("/api/system/upcoming")
def upcoming(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
    days: int = Query(default=2, ge=1, le=7),
) -> list[dict]:
    """앞으로의 예약 목록."""
    end = now() + timedelta(days=days)
    rows = db.execute(
        select(ContentItem)
        .where(
            ContentItem.status.in_([ContentStatus.SCHEDULED, ContentStatus.POSTING]),
            ContentItem.scheduled_at.is_not(None),
            ContentItem.scheduled_at <= end,
        )
        .order_by(ContentItem.scheduled_at)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "topic": r.topic,
            "status": r.status,
            "scheduled_at": as_aware(r.scheduled_at).isoformat() if r.scheduled_at else None,
            "category": r.category.name if r.category else "",
            "preview": r.body[:80],
        }
        for r in rows
    ]
