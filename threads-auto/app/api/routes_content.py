"""콘텐츠 CRUD / 생성 / 예약 / 즉시게시 / 취소 / 삭제."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, require_admin_csrf
from app.database import get_db
from app.logging_config import get_logger
from app.models import AdminUser, Category, ContentItem, ContentStatus, MediaType
from app.schemas.common import (
    ContentCreate,
    ContentListOut,
    ContentOut,
    ContentUpdate,
    GenerateRequest,
    Message,
    ScheduleRequest,
)
from app.services import dedupe, moderation, pipeline, publisher, quality, scheduling
from app.services.settings_service import get_setting
from app.utils.text import simhash

logger = get_logger("api.content")
router = APIRouter(prefix="/api/contents", tags=["contents"])


def _to_out(item: ContentItem) -> ContentOut:
    data = ContentOut.model_validate(item)
    data.category_name = item.category.name if item.category else ""
    return data


def _get_item(db: Session, content_id: int) -> ContentItem:
    item = db.get(ContentItem, content_id)
    if item is None:
        raise HTTPException(status_code=404, detail="콘텐츠를 찾을 수 없다.")
    return item


@router.get("", response_model=ContentListOut)
def list_contents(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
    status_filter: str | None = Query(default=None, alias="status"),
    category_id: int | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> ContentListOut:
    stmt = select(ContentItem)
    count_stmt = select(func.count(ContentItem.id))

    if status_filter:
        statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
        stmt = stmt.where(ContentItem.status.in_(statuses))
        count_stmt = count_stmt.where(ContentItem.status.in_(statuses))
    if category_id:
        stmt = stmt.where(ContentItem.category_id == category_id)
        count_stmt = count_stmt.where(ContentItem.category_id == category_id)
    if q:
        like = f"%{q}%"
        cond = or_(ContentItem.body.like(like), ContentItem.topic.like(like))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.execute(count_stmt).scalar_one())
    rows = db.execute(
        stmt.order_by(ContentItem.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    return ContentListOut(
        total=total, page=page, page_size=page_size, items=[_to_out(r) for r in rows]
    )


@router.get("/{content_id}", response_model=ContentOut)
def get_content(
    content_id: int, db: Session = Depends(get_db), _: AdminUser = Depends(get_current_admin)
) -> ContentOut:
    return _to_out(_get_item(db, content_id))


@router.post("", response_model=ContentOut, status_code=status.HTTP_201_CREATED)
def create_content(
    payload: ContentCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> ContentOut:
    """직접 쓴 글을 큐에 넣는다. 자동 생성과 같은 검사를 통과해야 한다."""
    cat = db.get(Category, payload.category_id) if payload.category_id else None
    mod = moderation.check(
        db, payload.body, requires_source_check=bool(cat and cat.requires_source_check)
    )
    if not mod.ok:
        raise HTTPException(status_code=400, detail=f"금칙어가 있다: {mod.reason_text}")

    q = quality.evaluate(mod.text, payload.hashtags)
    full_text = mod.text + ("\n\n" + " ".join(f"#{t}" for t in payload.hashtags) if payload.hashtags else "")
    dup = dedupe.check_duplicate(db, full_text)
    if dup.is_duplicate:
        raise HTTPException(status_code=409, detail=f"중복이다. {dup.reason}")

    ch, sh, vec, emb = dedupe.fingerprint(full_text)
    item = ContentItem(
        category_id=payload.category_id,
        topic=payload.topic or mod.text.splitlines()[0][:60],
        body=mod.text,
        hashtags=payload.hashtags,
        media_type=payload.media_type or MediaType.TEXT,
        image_url=payload.image_url,
        link_url=payload.link_url,
        source_url=payload.source_url,
        status=ContentStatus.NEEDS_REVIEW if mod.needs_fact_check else ContentStatus.QUEUED,
        status_reason=("출처 확인 필요: " + mod.reason_text) if mod.needs_fact_check else "직접 작성",
        quality_score=q.score,
        quality_report=q.report,
        content_hash=ch,
        simhash=sh,
        embedding=vec,
        embedding_provider=emb,
        created_by="manual",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _to_out(item)


@router.post("/generate", response_model=Message)
def generate(
    payload: GenerateRequest,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    """[AI 글 생성] 버튼."""
    cat = db.get(Category, payload.category_id) if payload.category_id else None
    created, failures = [], []
    for _i in range(payload.count):
        result = pipeline.run_once(db, category=cat, created_by="manual")
        if result.ok and result.content:
            created.append(result.content.id)
        else:
            failures.append(result.summary())
            if result.stage == "AI 생성":
                break
    return Message(
        ok=bool(created),
        message=f"{len(created)}개 생성, {len(failures)}개 실패",
        detail={"created": created, "failures": failures[:5]},
    )


@router.patch("/{content_id}", response_model=ContentOut)
def update_content(
    content_id: int,
    payload: ContentUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> ContentOut:
    """게시 전 글 수정.

    이미 게시된 글의 본문 수정은 Threads 공식 API 가 지원하지 않는다.
    게시된 글을 고치려면 /{id}/replace (삭제 후 재게시) 를 쓴다.
    """
    item = _get_item(db, content_id)
    if item.status == ContentStatus.POSTED:
        raise HTTPException(
            status_code=400,
            detail=(
                "이미 게시된 글은 수정할 수 없다. "
                "Threads 공식 API 에 게시물 수정 기능이 없기 때문이다. "
                "'삭제 후 재게시'를 사용한다."
            ),
        )
    if item.status == ContentStatus.POSTING:
        raise HTTPException(status_code=409, detail="게시 진행 중이라 수정할 수 없다.")

    if payload.body is not None:
        mod = moderation.check(db, payload.body)
        if not mod.ok:
            raise HTTPException(status_code=400, detail=f"금칙어가 있다: {mod.reason_text}")
        item.body = mod.text
    if payload.topic is not None:
        item.topic = payload.topic
    if payload.hashtags is not None:
        item.hashtags = [t.lstrip("#") for t in payload.hashtags][:5]
    if payload.category_id is not None:
        item.category_id = payload.category_id
    if payload.image_url is not None:
        item.image_url = payload.image_url or None
        item.media_type = MediaType.IMAGE if payload.image_url else MediaType.TEXT
    if payload.link_url is not None:
        item.link_url = payload.link_url or None
    if payload.source_url is not None:
        item.source_url = payload.source_url or None

    q = quality.evaluate(item.body, item.hashtags)
    item.quality_score = q.score
    item.quality_report = q.report
    item.content_hash = dedupe.content_hash(item.full_text)
    item.simhash = str(simhash(item.full_text))
    db.commit()
    db.refresh(item)
    return _to_out(item)


@router.post("/{content_id}/schedule", response_model=ContentOut)
def schedule(
    content_id: int,
    payload: ScheduleRequest,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> ContentOut:
    item = _get_item(db, content_id)
    if item.status == ContentStatus.POSTED:
        raise HTTPException(status_code=400, detail="이미 게시된 글이다.")
    scheduling.schedule_item(db, item, payload.scheduled_at)
    return _to_out(item)


@router.post("/{content_id}/cancel", response_model=ContentOut)
def cancel(
    content_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> ContentOut:
    item = _get_item(db, content_id)
    try:
        scheduling.cancel_item(db, item)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _to_out(item)


@router.post("/{content_id}/requeue", response_model=ContentOut)
def requeue(
    content_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> ContentOut:
    item = _get_item(db, content_id)
    if item.status == ContentStatus.POSTED:
        raise HTTPException(status_code=400, detail="이미 게시된 글이다.")
    scheduling.requeue_item(db, item)
    return _to_out(item)


@router.post("/{content_id}/approve", response_model=ContentOut)
def approve(
    content_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> ContentOut:
    """출처 확인이 끝난 NEEDS_REVIEW 글을 큐로 보낸다."""
    item = _get_item(db, content_id)
    if item.status != ContentStatus.NEEDS_REVIEW:
        raise HTTPException(status_code=400, detail="승인 대기 상태가 아니다.")
    item.status = ContentStatus.QUEUED
    item.status_reason = "관리자 승인 완료"
    db.commit()
    db.refresh(item)
    return _to_out(item)


@router.post("/{content_id}/publish", response_model=Message)
def publish_now(
    content_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    """[즉시 게시] 버튼. 자동 게시가 꺼져 있어도 동작하지만 하루 한도는 지킨다."""
    item = _get_item(db, content_id)
    result = publisher.publish_item(db, item, manual=True)
    if result.ok:
        return Message(
            message="게시 성공",
            detail={"media_id": result.media_id, "permalink": result.permalink},
        )
    raise HTTPException(
        status_code=400,
        detail=result.skipped_reason or result.error or "게시에 실패했다.",
    )


@router.post("/{content_id}/regenerate", response_model=Message)
def regenerate(
    content_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    """[재생성] 버튼. 기존 글은 취소하고 같은 카테고리로 새로 만든다."""
    item = _get_item(db, content_id)
    if item.status == ContentStatus.POSTED:
        raise HTTPException(status_code=400, detail="이미 게시된 글은 재생성할 수 없다.")
    cat = db.get(Category, item.category_id) if item.category_id else None
    item.status = ContentStatus.CANCELLED
    item.status_reason = "재생성으로 대체"
    item.scheduled_at = None
    db.commit()

    result = pipeline.run_once(db, category=cat, created_by="manual")
    if result.ok and result.content:
        return Message(message="재생성 완료", detail={"new_id": result.content.id})
    raise HTTPException(status_code=400, detail=result.summary())


@router.post("/{content_id}/replace", response_model=Message)
def replace(
    content_id: int,
    payload: ContentUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    """게시물 '수정' 대체 기능: Threads 에서 삭제한 뒤 새 내용으로 다시 올린다.

    Threads 공식 API 에는 게시물 수정 엔드포인트가 없다.
    """
    item = _get_item(db, content_id)
    if item.status != ContentStatus.POSTED:
        raise HTTPException(status_code=400, detail="게시된 글에만 쓸 수 있다.")
    if not payload.body:
        raise HTTPException(status_code=400, detail="새 본문이 필요하다.")

    mod = moderation.check(db, payload.body)
    if not mod.ok:
        raise HTTPException(status_code=400, detail=f"금칙어가 있다: {mod.reason_text}")

    result = publisher.replace_post(db, item, mod.text, payload.hashtags)
    if result.ok:
        return Message(
            message="삭제 후 재게시 완료",
            detail={"media_id": result.media_id, "permalink": result.permalink},
        )
    raise HTTPException(status_code=400, detail=result.error or result.skipped_reason)


@router.delete("/{content_id}/threads", response_model=Message)
def delete_on_threads(
    content_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    """Threads 에 올라간 게시물을 삭제한다(threads_delete 권한 필요, 24시간 100회 제한)."""
    item = _get_item(db, content_id)
    result = publisher.delete_post(db, item)
    if result.ok:
        return Message(message="Threads 게시물을 삭제했다.")
    raise HTTPException(status_code=400, detail=result.error)


@router.delete("/{content_id}", response_model=Message)
def delete_content(
    content_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    """DB 에서 삭제한다. Threads 에 이미 올라간 글은 남는다."""
    item = _get_item(db, content_id)
    warn = ""
    if item.status == ContentStatus.POSTED and not item.deleted_on_threads:
        warn = " (Threads 에 올라간 게시물은 그대로 남는다. 필요하면 먼저 'Threads 삭제'를 쓴다)"
    db.delete(item)
    db.commit()
    return Message(message=f"삭제했다.{warn}")


@router.post("/queue/fill", response_model=Message)
def fill_queue(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    target = int(get_setting(db, "queue_target_size") or 30)
    result = pipeline.fill_queue(db, target=target, max_new=10)
    return Message(message=f"{result['created']}개 생성했다.", detail=result)


@router.post("/schedule/plan", response_model=Message)
def plan_schedule(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    results = scheduling.plan_upcoming(db, days=2)
    total = sum(r.get("assigned", 0) for r in results)
    return Message(message=f"{total}건을 예약에 배정했다.", detail={"days": results})
