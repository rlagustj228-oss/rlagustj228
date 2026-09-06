"""콘텐츠 생성 파이프라인.

[주제 선택] → [AI 생성] → [금칙어/위험표현] → [중복검사] → [품질검사] → [큐 등록]

각 단계에서 걸러진 글은 버리지 않고 REJECTED 상태로 남겨 이유를 확인할 수 있게 한다.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.embeddings import build_embedder
from app.ai.generator import ContentGenerator, Draft, GenerationError
from app.config import settings
from app.logging_config import get_logger
from app.models import AIGenerationLog, Category, ContentItem, ContentStatus, EventLevel
from app.services import dedupe, moderation, quality
from app.services.settings_service import get_setting, record_event
from app.utils.text import simhash
from app.utils.timeutil import now

logger = get_logger("services.pipeline")

# 같은 소재를 이 기간 안에 다시 쓰지 않는다.
TOPIC_COOLDOWN_DAYS = 14


@dataclass(slots=True)
class PipelineResult:
    ok: bool
    content: ContentItem | None
    stage: str                # 어느 단계에서 끝났는지
    reason: str = ""
    similarity: float = 0.0
    quality_score: float = 0.0
    attempts: int = 1

    def summary(self) -> str:
        if self.ok:
            status = self.content.status if self.content else "?"
            return f"생성 성공 (#{self.content.id if self.content else '-'} / {status})"
        return f"{self.stage} 단계에서 폐기: {self.reason}"


def _topic_recently_used(db: Session, topic: str) -> bool:
    if not topic:
        return False
    since = now() - timedelta(days=TOPIC_COOLDOWN_DAYS)
    hit = db.execute(
        select(ContentItem.id)
        .where(
            ContentItem.topic == topic,
            ContentItem.created_at >= since,
            ContentItem.status.in_(
                [
                    ContentStatus.POSTED,
                    ContentStatus.QUEUED,
                    ContentStatus.SCHEDULED,
                    ContentStatus.NEEDS_REVIEW,
                ]
            ),
        )
        .limit(1)
    ).scalars().first()
    return hit is not None


def _persist(
    db: Session,
    draft: Draft,
    *,
    status: str,
    reason: str,
    body: str,
    quality_score: float = 0.0,
    quality_report: dict | None = None,
    fingerprints: tuple[str, str, list[float] | None, str] | None = None,
    created_by: str = "auto",
) -> ContentItem:
    ch, sh, vec, emb_name = fingerprints or ("", "", None, "")
    item = ContentItem(
        category_id=draft.category_id,
        topic=draft.topic,
        body=body,
        hashtags=draft.hashtags,
        status=status,
        status_reason=reason[:2000],
        quality_score=quality_score,
        quality_report=quality_report or {},
        ai_provider=draft.provider,
        ai_model=draft.model,
        format_name=draft.format_key,
        content_hash=ch,
        simhash=sh,
        embedding=vec,
        embedding_provider=emb_name,
        created_by=created_by,
    )
    db.add(item)
    db.flush()
    return item


def run_once(
    db: Session,
    *,
    category: Category | None = None,
    generator: ContentGenerator | None = None,
    created_by: str = "auto",
    max_attempts: int | None = None,
) -> PipelineResult:
    """콘텐츠 1건을 만들어 큐에 넣는다. 중복/품질로 걸리면 정해진 횟수만큼 재생성한다."""
    max_attempts = max_attempts or settings.ai_max_generation_attempts
    generator = generator or ContentGenerator(db)
    embedder = build_embedder(str(get_setting(db, "embedding_provider") or "local"))
    threshold = float(get_setting(db, "similarity_threshold") or 0.82)

    last_reason = ""
    last_stage = "생성"
    last_similarity = 0.0
    last_quality = 0.0

    for attempt in range(1, max_attempts + 1):
        # ---------------- 1. 주제 선택 + AI 생성 ----------------
        try:
            draft = generator.generate(category=category)
        except GenerationError as exc:
            record_event(
                db, level=EventLevel.WARNING, event="AI_GENERATION_FAILED",
                message=str(exc), detail={"attempt": attempt},
            )
            return PipelineResult(
                ok=False, content=None, stage="AI 생성", reason=str(exc), attempts=attempt
            )

        cat = db.get(Category, draft.category_id) if draft.category_id else None

        # ---------------- 2. 금칙어 / 위험 표현 / 개인정보 ----------------
        mod = moderation.check(
            db,
            draft.body,
            requires_source_check=bool(cat and cat.requires_source_check) or draft.needs_fact_check,
        )
        body = mod.text  # 개인정보가 제거된 본문
        if not mod.ok:
            last_stage, last_reason = "금칙어 검사", mod.reason_text
            _persist(
                db, draft, status=ContentStatus.REJECTED, reason=last_reason, body=body,
                created_by=created_by,
            )
            db.commit()
            logger.info("[파이프라인] %d회차 금칙어로 폐기: %s", attempt, last_reason)
            continue

        # ---------------- 3. 중복 검사 ----------------
        if _topic_recently_used(db, draft.topic):
            last_stage = "중복 검사"
            last_reason = f"최근 {TOPIC_COOLDOWN_DAYS}일 안에 같은 소재를 이미 썼다: {draft.topic}"
            _persist(
                db, draft, status=ContentStatus.REJECTED, reason=last_reason, body=body,
                created_by=created_by,
            )
            db.commit()
            logger.info("[파이프라인] %d회차 소재 중복으로 폐기", attempt)
            continue

        full_text = f"{body}\n\n" + " ".join(f"#{t}" for t in draft.hashtags) if draft.hashtags else body
        vector = embedder.embed(full_text)
        dup = dedupe.check_duplicate(
            db, full_text, embedder=embedder, threshold=threshold, vector=vector
        )
        last_similarity = dup.score
        if dup.is_duplicate:
            last_stage, last_reason = "중복 검사", dup.reason
            item = _persist(
                db, draft, status=ContentStatus.REJECTED, reason=last_reason, body=body,
                fingerprints=(dedupe.content_hash(full_text), str(simhash(full_text)), vector, embedder.name),
                created_by=created_by,
            )
            _mark_ai_log(db, item, rejected="duplicate", similarity=dup.score)
            db.commit()
            logger.info("[파이프라인] %d회차 중복으로 폐기 (유사도 %.2f)", attempt, dup.score)
            continue

        # ---------------- 4. 품질 검사 ----------------
        q = quality.evaluate(body, draft.hashtags)
        last_quality = q.score
        if not q.ok:
            last_stage, last_reason = "품질 검사", q.issue_text
            item = _persist(
                db, draft, status=ContentStatus.REJECTED, reason=last_reason, body=body,
                quality_score=q.score, quality_report=q.report,
                fingerprints=(dedupe.content_hash(full_text), str(simhash(full_text)), vector, embedder.name),
                created_by=created_by,
            )
            _mark_ai_log(db, item, rejected="quality", similarity=dup.score)
            db.commit()
            logger.info("[파이프라인] %d회차 품질 미달로 폐기 (%.1f점): %s", attempt, q.score, q.issue_text)
            continue

        # ---------------- 5. 큐 등록 ----------------
        # 출처 확인이 필요한 글은 자동 게시하지 않고 사람 승인 대기로 보낸다.
        needs_review = mod.needs_fact_check
        status = ContentStatus.NEEDS_REVIEW if needs_review else ContentStatus.QUEUED
        reason = (
            "출처 확인이 필요해 승인 대기로 넣었다. " + mod.reason_text
            if needs_review
            else "검사 통과"
        )
        item = _persist(
            db, draft, status=status, reason=reason, body=body,
            quality_score=q.score, quality_report=q.report,
            fingerprints=(dedupe.content_hash(full_text), str(simhash(full_text)), vector, embedder.name),
            created_by=created_by,
        )
        _mark_ai_log(db, item, rejected="", similarity=dup.score)
        db.commit()
        logger.info(
            "[파이프라인] 생성 완료 #%s status=%s 품질 %.1f 유사도 %.2f",
            item.id, status, q.score, dup.score,
        )
        return PipelineResult(
            ok=True, content=item, stage="완료", reason=reason,
            similarity=dup.score, quality_score=q.score, attempts=attempt,
        )

    record_event(
        db, level=EventLevel.WARNING, event="PIPELINE_EXHAUSTED",
        message=f"{max_attempts}회 시도했지만 통과한 글이 없다.",
        detail={"last_stage": last_stage, "last_reason": last_reason},
        commit=True,
    )
    return PipelineResult(
        ok=False, content=None, stage=last_stage, reason=last_reason,
        similarity=last_similarity, quality_score=last_quality, attempts=max_attempts,
    )


def _mark_ai_log(db: Session, item: ContentItem, *, rejected: str, similarity: float) -> None:
    """직전 AI 생성 로그에 결과를 연결한다."""
    log = db.execute(
        select(AIGenerationLog).order_by(AIGenerationLog.id.desc()).limit(1)
    ).scalars().first()
    if log and log.content_id is None:
        log.content_id = item.id
        log.rejected_reason = rejected
        log.similarity_score = similarity
        db.flush()


def fill_queue(db: Session, *, target: int | None = None, max_new: int = 10) -> dict:
    """큐가 목표치보다 적으면 채운다. 스케줄러가 주기적으로 호출한다."""
    target = target or int(get_setting(db, "queue_target_size") or 30)
    current = int(
        db.execute(
            select(func.count(ContentItem.id)).where(
                ContentItem.status.in_([ContentStatus.QUEUED, ContentStatus.SCHEDULED])
            )
        ).scalar_one()
    )
    need = max(0, target - current)
    to_make = min(need, max_new)
    made, failed = 0, 0
    reasons: list[str] = []

    for _ in range(to_make):
        result = run_once(db)
        if result.ok:
            made += 1
        else:
            failed += 1
            reasons.append(result.reason)
            # AI 호출 자체가 막힌 경우(키 오류/쿼터)면 더 돌려도 소용없다.
            if result.stage == "AI 생성":
                break

    logger.info("[큐 충전] 현재 %d개 / 목표 %d개 → 신규 %d개 생성, %d개 실패", current, target, made, failed)
    return {
        "current": current,
        "target": target,
        "created": made,
        "failed": failed,
        "reasons": reasons[:5],
    }
