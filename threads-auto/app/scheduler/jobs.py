"""스케줄러가 실행하는 작업들.

모든 작업은 자체 DB 세션을 열고, 예외를 절대 밖으로 던지지 않는다.
(작업 하나가 죽어도 스케줄러 전체가 멈추면 안 된다)
"""
from __future__ import annotations

from app.database import session_scope
from app.logging_config import get_logger
from app.models import EventLevel
from app.services import pipeline, publisher, scheduling
from app.services.settings_service import get_setting, record_event
from app.threads import token_manager

logger = get_logger("scheduler.jobs")


def _safe(name: str, fn) -> None:
    try:
        fn()
    except Exception:
        logger.exception("[스케줄러] '%s' 작업 실패", name)
        try:
            with session_scope() as db:
                record_event(
                    db, level=EventLevel.ERROR, event="JOB_FAILED",
                    message=f"스케줄러 작업 '{name}' 실패", detail={"job": name},
                )
        except Exception:
            logger.exception("[스케줄러] 실패 이벤트 기록도 실패했다")


# --------------------------------------------------------------------------- #
def tick_publish() -> None:
    """1분마다: 예약 시각이 된 글을 게시한다."""

    def _run() -> None:
        with session_scope() as db:
            results = publisher.publish_due(db)
        for r in results:
            if r.ok:
                logger.info("[tick] 게시 성공 #%s %s", r.content_id, r.permalink)
            elif r.skipped_reason:
                logger.debug("[tick] 건너뜀 #%s: %s", r.content_id, r.skipped_reason)

    _safe("tick_publish", _run)


def plan_schedule() -> None:
    """예약 슬롯에 큐의 글을 배정한다."""

    def _run() -> None:
        with session_scope() as db:
            scheduling.plan_upcoming(db, days=2)

    _safe("plan_schedule", _run)


def refill_queue() -> None:
    """큐가 부족하면 AI 로 채운다."""

    def _run() -> None:
        with session_scope() as db:
            if not get_setting(db, "auto_generate_enabled"):
                logger.debug("[queue] 자동 생성이 꺼져 있다.")
                return
            target = int(get_setting(db, "queue_target_size") or 30)
            minimum = int(get_setting(db, "queue_min_size") or 10)
            from sqlalchemy import func, select

            from app.models import ContentItem, ContentStatus

            current = int(
                db.execute(
                    select(func.count(ContentItem.id)).where(
                        ContentItem.status.in_([ContentStatus.QUEUED, ContentStatus.SCHEDULED])
                    )
                ).scalar_one()
            )
            if current >= minimum:
                logger.debug("[queue] 충분하다 (%d개 >= 최소 %d개)", current, minimum)
                return
            pipeline.fill_queue(db, target=target, max_new=5)

    _safe("refill_queue", _run)


def refresh_token() -> None:
    """장기 토큰 만료 전에 갱신한다."""

    def _run() -> None:
        with session_scope() as db:
            if token_manager.refresh_if_needed(db):
                record_event(db, event="TOKEN_REFRESHED", message="Threads 장기 토큰을 갱신했다.")

    _safe("refresh_token", _run)


def check_quota() -> None:
    """Threads 게시 쿼터를 확인한다(rate limit 대응)."""

    def _run() -> None:
        with session_scope() as db:
            account = token_manager.get_account(db)
            if account is None or account.auth_failed:
                return
            result = publisher.check_publishing_limit(db)
            if result.get("ok"):
                logger.info(
                    "[quota] Threads 게시 쿼터 %s/%s",
                    result.get("quota_usage"), result.get("quota_total"),
                )

    _safe("check_quota", _run)


def housekeeping() -> None:
    """멈춰 있는 잠금 회수 등 정리 작업."""

    def _run() -> None:
        with session_scope() as db:
            publisher.release_stale_locks(db)

    _safe("housekeeping", _run)
