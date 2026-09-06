"""게시 실행부.

- 예약 시각이 된 글을 Threads 에 올린다.
- 실패하면 지수 백오프로 재시도하고, 재시도를 소진하면 FAILED 로 남긴다.
- 안전장치(하루 한도, 최소 간격, 카테고리 한도, 연속 실패 중지, 인증 실패 중지)를 모두 여기서 건다.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.logging_config import get_logger
from app.models import (
    Category,
    ContentItem,
    ContentStatus,
    EventLevel,
    MediaType,
    PostLog,
)
from app.services.settings_service import (
    get_setting,
    is_autopost_enabled,
    record_event,
    register_failure,
    reset_failures,
)
from app.threads import errors as E
from app.threads import token_manager
from app.threads.client import CONTAINER_IMAGE, CONTAINER_TEXT, ThreadsClient
from app.utils.timeutil import as_aware, day_bounds, now

logger = get_logger("threads.publish")

# 재시도 백오프(분). 마지막 값을 넘으면 실패 확정.
RETRY_BACKOFF_MINUTES = [2, 10, 30, 90]
# POSTING 상태로 이 시간 이상 멈춰 있으면 죽은 잠금으로 보고 회수한다.
STALE_LOCK_MINUTES = 15


@dataclass(slots=True)
class PublishResult:
    ok: bool
    content_id: int
    media_id: str = ""
    permalink: str = ""
    error: str = ""
    error_code: str = ""
    retryable: bool = False
    skipped_reason: str = ""
    logs: list[dict] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# 안전장치
# --------------------------------------------------------------------------- #
def posted_today_count(db: Session) -> int:
    start, end = day_bounds(now().date())
    return int(
        db.execute(
            select(func.count(ContentItem.id)).where(
                ContentItem.status == ContentStatus.POSTED,
                ContentItem.posted_at >= start,
                ContentItem.posted_at < end,
            )
        ).scalar_one()
    )


def posted_today_by_category(db: Session, category_id: int | None) -> int:
    if not category_id:
        return 0
    start, end = day_bounds(now().date())
    return int(
        db.execute(
            select(func.count(ContentItem.id)).where(
                ContentItem.status == ContentStatus.POSTED,
                ContentItem.category_id == category_id,
                ContentItem.posted_at >= start,
                ContentItem.posted_at < end,
            )
        ).scalar_one()
    )


def last_posted_at(db: Session):
    return as_aware(
        db.execute(
            select(func.max(ContentItem.posted_at)).where(
                ContentItem.status == ContentStatus.POSTED
            )
        ).scalar()
    )


def check_guards(db: Session, item: ContentItem, *, manual: bool = False) -> tuple[bool, str]:
    """게시해도 되는 상태인지 확인한다. (가능여부, 사유)"""
    if not manual and not is_autopost_enabled(db):
        return False, f"자동 게시가 꺼져 있다. ({get_setting(db, 'stopped_reason') or '수동 OFF'})"

    account = token_manager.get_account(db)
    if account is None:
        return False, "연결된 Threads 계정이 없다."
    if account.auth_failed:
        return False, f"Threads 인증 실패 상태다: {account.auth_failed_reason}"

    # 하루 한도는 수동 게시에도 적용한다(계정 보호 목적).
    daily_limit = int(get_setting(db, "daily_post_limit") or 0)
    if daily_limit and posted_today_count(db) >= daily_limit:
        return False, f"오늘 게시 한도({daily_limit}개)에 도달했다."

    if item.category_id:
        cat = db.get(Category, item.category_id)
        if cat and cat.daily_limit and posted_today_by_category(db, cat.id) >= cat.daily_limit:
            return False, f"'{cat.name}' 카테고리 하루 한도({cat.daily_limit}개)에 도달했다."

    if not manual:
        gap = int(get_setting(db, "min_interval_minutes") or 0)
        last = last_posted_at(db)
        if gap and last:
            elapsed = (now() - last).total_seconds() / 60
            if elapsed < gap:
                return False, f"최소 간격 미충족 ({elapsed:.0f}분 경과 / {gap}분 필요)"

    return True, ""


# --------------------------------------------------------------------------- #
# 게시
# --------------------------------------------------------------------------- #
def _log_writer(db: Session, item: ContentItem, bucket: list[dict]):
    def _write(record: dict) -> None:
        bucket.append(dict(record))
        db.add(
            PostLog(
                content_id=item.id,
                action=record.get("action") or "",
                success=bool(record.get("success")),
                request_at=record.get("request_at"),
                response_at=record.get("response_at"),
                duration_ms=int(record.get("duration_ms") or 0),
                http_status=record.get("http_status"),
                endpoint=str(record.get("endpoint") or "")[:500],
                request_payload=record.get("request_payload"),
                response_body=record.get("response_body"),
                threads_media_id=record.get("threads_media_id"),
                error_code=record.get("error_code"),
                error_subcode=record.get("error_subcode"),
                error_message=record.get("error_message"),
                retry_count=item.retry_count,
            )
        )
        db.flush()

    return _write


def _acquire_lock(db: Session, item: ContentItem) -> bool:
    """동시에 두 번 게시되지 않도록 상태를 POSTING 으로 선점한다."""
    allowed = (ContentStatus.SCHEDULED, ContentStatus.QUEUED, ContentStatus.NEEDS_REVIEW,
               ContentStatus.FAILED, ContentStatus.DRAFT)
    result = db.execute(
        update(ContentItem)
        .where(ContentItem.id == item.id, ContentItem.status.in_(allowed))
        .values(status=ContentStatus.POSTING, locked_at=now())
    )
    db.commit()
    if result.rowcount == 0:
        return False
    db.refresh(item)
    return True


def release_stale_locks(db: Session) -> int:
    """죽은 POSTING 잠금을 회수한다(프로세스가 게시 도중 죽은 경우)."""
    cutoff = now() - timedelta(minutes=STALE_LOCK_MINUTES)
    result = db.execute(
        update(ContentItem)
        .where(ContentItem.status == ContentStatus.POSTING, ContentItem.locked_at < cutoff)
        .values(status=ContentStatus.SCHEDULED, locked_at=None)
    )
    db.commit()
    if result.rowcount:
        logger.warning("멈춰 있던 POSTING 잠금 %d건을 회수했다.", result.rowcount)
    return int(result.rowcount)


def publish_item(
    db: Session,
    item: ContentItem,
    *,
    manual: bool = False,
    client: ThreadsClient | None = None,
) -> PublishResult:
    """글 1건을 실제로 게시한다."""
    ok, reason = check_guards(db, item, manual=manual)
    if not ok:
        logger.info("게시 보류 #%s: %s", item.id, reason)
        return PublishResult(ok=False, content_id=item.id, skipped_reason=reason)

    if item.status == ContentStatus.POSTED:
        return PublishResult(
            ok=True, content_id=item.id, media_id=item.threads_media_id or "",
            permalink=item.permalink or "", skipped_reason="이미 게시된 글이다.",
        )

    if not _acquire_lock(db, item):
        return PublishResult(
            ok=False, content_id=item.id, skipped_reason="다른 작업이 이미 게시 중이다."
        )

    bucket: list[dict] = []
    owns_client = client is None
    try:
        if client is None:
            client = token_manager.build_client(db, on_call=_log_writer(db, item, bucket))
        else:
            client.on_call = _log_writer(db, item, bucket)

        text = item.full_text

        # 1) 컨테이너 생성
        if item.media_type == MediaType.IMAGE and item.image_url:
            creation_id = client.create_container(
                text=text, media_type=CONTAINER_IMAGE,
                image_url=item.image_url, content_id=item.id,
            )
        else:
            # 링크 글은 TEXT + link_attachment 로 보낸다(공식 방식).
            creation_id = client.create_container(
                text=text, media_type=CONTAINER_TEXT,
                link_attachment=item.link_url or None, content_id=item.id,
            )
        item.threads_creation_id = creation_id
        db.commit()

        # 2) 미디어 처리 대기 (이미지/영상은 즉시 발행하면 실패할 수 있다)
        if item.media_type == MediaType.IMAGE and settings.threads_media_wait_seconds > 0:
            time.sleep(settings.threads_media_wait_seconds)

        # 3) 발행
        media_id = client.publish_container(creation_id, content_id=item.id)

        # 4) permalink 조회 (실패해도 게시는 성공이므로 무시한다)
        permalink = ""
        try:
            info = client.get_media(media_id, fields="id,permalink,timestamp", content_id=item.id)
            permalink = str(info.get("permalink") or "")
        except E.ThreadsError as exc:
            logger.info("permalink 조회 실패(게시는 성공): %s", exc)

        item.status = ContentStatus.POSTED
        item.threads_media_id = media_id
        item.permalink = permalink
        item.posted_at = now()
        item.locked_at = None
        item.last_error_code = None
        item.last_error_message = None
        item.status_reason = "게시 성공"
        db.commit()

        reset_failures(db)
        record_event(
            db, event="POST_SUCCESS", message=f"#{item.id} 게시 성공",
            detail={"media_id": media_id, "permalink": permalink}, commit=True,
        )
        logger.info("게시 성공 #%s media_id=%s %s", item.id, media_id, permalink)
        return PublishResult(
            ok=True, content_id=item.id, media_id=media_id, permalink=permalink, logs=bucket
        )

    except E.ThreadsAuthError as exc:
        item.status = ContentStatus.FAILED
        item.locked_at = None
        item.last_error_code = exc.code or "AUTH"
        item.last_error_message = exc.message
        item.status_reason = f"인증 실패: {exc.message}"
        db.commit()
        token_manager.mark_auth_failed(db, exc.message)
        logger.critical("인증 실패로 게시 중단 #%s: %s", item.id, exc)
        return PublishResult(
            ok=False, content_id=item.id, error=exc.message,
            error_code=str(exc.code or "AUTH"), retryable=False, logs=bucket,
        )

    except E.ThreadsError as exc:
        return _handle_failure(db, item, exc, bucket)

    except Exception as exc:  # 예상치 못한 오류도 잠금을 풀어야 한다
        logger.exception("게시 중 예기치 못한 오류 #%s", item.id)
        return _handle_failure(
            db, item,
            E.ThreadsTransientError(f"예기치 못한 오류: {exc}"),
            bucket,
        )
    finally:
        if owns_client and client is not None:
            client.close()


def _handle_failure(
    db: Session, item: ContentItem, exc: E.ThreadsError, bucket: list[dict]
) -> PublishResult:
    item.retry_count += 1
    item.last_error_code = str(exc.code or type(exc).__name__)
    item.last_error_message = exc.message
    item.locked_at = None

    # 0 을 유효한 값으로 다뤄야 하므로 or 연산을 쓰지 않는다.
    raw_retries = get_setting(db, "max_publish_retries")
    max_retries = int(raw_retries) if raw_retries is not None else settings.max_publish_retries

    if exc.retryable and item.retry_count <= max_retries:
        delay = RETRY_BACKOFF_MINUTES[min(item.retry_count - 1, len(RETRY_BACKOFF_MINUTES) - 1)]
        if isinstance(exc, E.ThreadsRateLimitError):
            delay = max(delay, exc.retry_after // 60)
        item.status = ContentStatus.SCHEDULED
        item.scheduled_at = now() + timedelta(minutes=delay)
        item.status_reason = f"{item.retry_count}회차 실패 → {delay}분 뒤 재시도: {exc.message}"
        db.commit()
        record_event(
            db, level=EventLevel.WARNING, event="POST_RETRY",
            message=f"#{item.id} {item.retry_count}회차 실패, {delay}분 뒤 재시도",
            detail=exc.as_dict(), commit=True,
        )
        logger.warning("게시 실패 #%s (%d회차) → %d분 뒤 재시도: %s", item.id, item.retry_count, delay, exc)
        return PublishResult(
            ok=False, content_id=item.id, error=exc.message,
            error_code=str(exc.code or ""), retryable=True, logs=bucket,
        )

    item.status = ContentStatus.FAILED
    item.status_reason = f"재시도 소진({item.retry_count}회): {exc.message}"
    db.commit()
    count = register_failure(db, f"#{item.id} {exc.message}")
    record_event(
        db, level=EventLevel.ERROR, event="POST_FAILED",
        message=f"#{item.id} 게시 최종 실패 (연속 실패 {count}회)",
        detail=exc.as_dict(), commit=True,
    )
    logger.error("게시 최종 실패 #%s: %s", item.id, exc)
    return PublishResult(
        ok=False, content_id=item.id, error=exc.message,
        error_code=str(exc.code or ""), retryable=False, logs=bucket,
    )


# --------------------------------------------------------------------------- #
# 스케줄러가 부르는 진입점
# --------------------------------------------------------------------------- #
def due_items(db: Session, *, limit: int = 5) -> list[ContentItem]:
    return list(
        db.execute(
            select(ContentItem)
            .where(
                ContentItem.status == ContentStatus.SCHEDULED,
                ContentItem.scheduled_at.is_not(None),
                ContentItem.scheduled_at <= now(),
            )
            .order_by(ContentItem.scheduled_at)
            .limit(limit)
        ).scalars().all()
    )


def publish_due(db: Session) -> list[PublishResult]:
    """예약 시각이 지난 글을 게시한다. 스케줄러가 1분마다 호출한다."""
    release_stale_locks(db)

    if not is_autopost_enabled(db):
        return []

    results: list[PublishResult] = []
    for item in due_items(db):
        results.append(publish_item(db, item))
        # 한 번에 몰아서 올리지 않는다. 최소 간격 가드가 나머지를 다음 주기로 넘긴다.
        if results[-1].ok:
            break
    return results


# --------------------------------------------------------------------------- #
# 조회 / 삭제 / (수정 대체) 교체
# --------------------------------------------------------------------------- #
def check_publishing_limit(db: Session) -> dict:
    """Threads 의 24시간 게시 쿼터를 조회해 계정에 반영한다."""
    account = token_manager.get_account(db)
    if account is None:
        return {"ok": False, "error": "연결된 계정이 없다."}
    try:
        with token_manager.build_client(db) as client:
            payload = client.get_publishing_limit()
    except E.ThreadsAuthError as exc:
        token_manager.mark_auth_failed(db, exc.message)
        return {"ok": False, "error": exc.message}
    except E.ThreadsError as exc:
        return {"ok": False, "error": exc.message}

    data = (payload.get("data") or [{}])[0] if isinstance(payload.get("data"), list) else payload
    quota_usage = int(data.get("quota_usage") or 0)
    config = data.get("config") or {}
    quota_total = int(config.get("quota_total") or 0)

    account.quota_used = quota_usage
    account.quota_total = quota_total
    account.quota_checked_at = now()
    db.commit()
    return {"ok": True, "quota_usage": quota_usage, "quota_total": quota_total, "raw": data}


def delete_post(db: Session, item: ContentItem) -> PublishResult:
    """게시된 글을 Threads 에서 삭제한다.

    공식 지원 기능이지만 threads_delete 권한이 필요하고 24시간당 100회 제한이 있다.
    """
    if not item.threads_media_id:
        return PublishResult(
            ok=False, content_id=item.id, error="Threads 게시물 ID 가 없어 삭제할 수 없다."
        )
    bucket: list[dict] = []
    try:
        with token_manager.build_client(db, on_call=_log_writer(db, item, bucket)) as client:
            client.delete_media(item.threads_media_id, content_id=item.id)
    except E.ThreadsAuthError as exc:
        token_manager.mark_auth_failed(db, exc.message)
        return PublishResult(ok=False, content_id=item.id, error=exc.message, logs=bucket)
    except E.ThreadsError as exc:
        return PublishResult(
            ok=False, content_id=item.id, error=exc.message,
            error_code=str(exc.code or ""), logs=bucket,
        )

    item.deleted_on_threads = True
    item.status_reason = "Threads 에서 삭제됨"
    db.commit()
    record_event(
        db, event="POST_DELETED", message=f"#{item.id} Threads 게시물 삭제",
        detail={"media_id": item.threads_media_id}, commit=True,
    )
    return PublishResult(ok=True, content_id=item.id, media_id=item.threads_media_id, logs=bucket)


def replace_post(db: Session, item: ContentItem, new_body: str, new_hashtags: list[str] | None = None):
    """게시물 '수정' 대체 동작.

    Threads 공식 API 에는 게시물 수정 엔드포인트가 없다.
    따라서 기존 글을 삭제하고 새 내용으로 다시 게시한다.
    삭제가 실패하면 원본을 남긴 채 중단한다(중복 게시 방지).
    """
    if not item.threads_media_id:
        return PublishResult(
            ok=False, content_id=item.id,
            error="아직 게시되지 않은 글이다. 수정 후 그냥 게시하면 된다.",
        )

    deleted = delete_post(db, item)
    if not deleted.ok:
        return PublishResult(
            ok=False, content_id=item.id,
            error=f"기존 글 삭제 실패로 교체를 중단했다: {deleted.error}",
        )

    item.body = new_body
    if new_hashtags is not None:
        item.hashtags = new_hashtags
    item.status = ContentStatus.QUEUED
    item.threads_media_id = None
    item.threads_creation_id = None
    item.permalink = None
    item.posted_at = None
    item.retry_count = 0
    item.deleted_on_threads = False
    item.status_reason = "수정 후 재게시 대기"
    db.commit()

    return publish_item(db, item, manual=True)


__all__ = [
    "PublishResult",
    "check_guards",
    "check_publishing_limit",
    "delete_post",
    "due_items",
    "last_posted_at",
    "posted_today_count",
    "publish_due",
    "publish_item",
    "release_stale_locks",
    "replace_post",
]
