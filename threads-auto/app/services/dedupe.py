"""중복 검사.

문자열이 똑같은지만 보지 않는다. 세 가지 신호를 함께 본다.
  1) 정확 일치      : 정규화 후 SHA-256 해시
  2) 어휘/문장구조  : Jaccard(단어+문자 3-gram) + SimHash 해밍거리
  3) 의미           : 임베딩 코사인 유사도
     - 기본값은 로컬 해싱 임베딩이라 외부 API 요금이 들지 않는다.
     - EMBEDDING_PROVIDER 를 gemini/openai 로 바꾸면 더 정확해진다.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.ai.embeddings import Embedder, build_embedder
from app.logging_config import get_logger
from app.models import ContentItem, ContentStatus
from app.services.settings_service import get_setting
from app.utils.crypto import sha256_hex
from app.utils.text import (
    cosine,
    jaccard,
    keyword_containment,
    normalize,
    simhash,
    simhash_similarity,
)
from app.utils.timeutil import now

logger = get_logger("services.dedupe")

# 비교 대상 범위
COMPARE_LIMIT = 400
COMPARE_DAYS = 120

# SimHash 는 무관한 글도 0.5~0.6 정도가 나온다. 그 위 구간만 의미 있게 본다.
SIMHASH_FLOOR = 0.62
# 내용어 겹침은 강한 신호지만 단독으로 과잉 차단하지 않도록 살짝 낮춰 반영한다.
KEYWORD_WEIGHT = 0.9


@dataclass(slots=True)
class DuplicateCheck:
    is_duplicate: bool
    score: float
    matched_id: int | None = None
    matched_topic: str = ""
    reason: str = ""
    detail: dict | None = None


def content_hash(text: str) -> str:
    return sha256_hex(normalize(text))


def _rescale_simhash(value: float) -> float:
    if value <= SIMHASH_FLOOR:
        return 0.0
    return min(1.0, (value - SIMHASH_FLOOR) / (1.0 - SIMHASH_FLOOR))


def combined_similarity(
    a_text: str,
    b_text: str,
    *,
    a_vec: list[float] | None = None,
    b_vec: list[float] | None = None,
    a_simhash: int | None = None,
    b_simhash: int | None = None,
) -> tuple[float, dict]:
    """0.0~1.0 유사도와 각 신호의 세부값."""
    jac = jaccard(a_text, b_text)
    sh = simhash_similarity(
        a_simhash if a_simhash is not None else simhash(a_text),
        b_simhash if b_simhash is not None else simhash(b_text),
    )
    sh_scaled = _rescale_simhash(sh)
    # 표현만 바꾼 글은 어휘 n-gram 이 잘 안 겹친다. 내용어 겹침으로 보완한다.
    kw = keyword_containment(a_text, b_text)
    lexical = max(jac, sh_scaled, kw * KEYWORD_WEIGHT)
    semantic = cosine(a_vec, b_vec) if (a_vec and b_vec) else 0.0
    score = max(lexical, semantic)
    return score, {
        "jaccard": round(jac, 4),
        "simhash_raw": round(sh, 4),
        "simhash_scaled": round(sh_scaled, 4),
        "keyword": round(kw, 4),
        "semantic": round(semantic, 4),
        "final": round(score, 4),
    }


def candidates(db: Session, *, exclude_id: int | None = None) -> list[ContentItem]:
    """비교 대상: 이미 게시했거나 큐에 들어 있는 글."""
    stmt = (
        select(ContentItem)
        .where(
            ContentItem.status.in_(
                [
                    ContentStatus.POSTED,
                    ContentStatus.QUEUED,
                    ContentStatus.SCHEDULED,
                    ContentStatus.POSTING,
                    ContentStatus.NEEDS_REVIEW,
                ]
            ),
            or_(
                ContentItem.created_at >= now() - timedelta(days=COMPARE_DAYS),
                ContentItem.status == ContentStatus.POSTED,
            ),
        )
        .order_by(ContentItem.created_at.desc())
        .limit(COMPARE_LIMIT)
    )
    if exclude_id:
        stmt = stmt.where(ContentItem.id != exclude_id)
    return list(db.execute(stmt).scalars().all())


def check_duplicate(
    db: Session,
    text: str,
    *,
    embedder: Embedder | None = None,
    threshold: float | None = None,
    exclude_id: int | None = None,
    vector: list[float] | None = None,
) -> DuplicateCheck:
    threshold = threshold if threshold is not None else float(
        get_setting(db, "similarity_threshold") or 0.82
    )
    embedder = embedder or build_embedder(str(get_setting(db, "embedding_provider") or "local"))

    new_hash = content_hash(text)
    exact = db.execute(
        select(ContentItem).where(ContentItem.content_hash == new_hash).limit(1)
    ).scalars().first()
    if exact and exact.id != exclude_id:
        return DuplicateCheck(
            is_duplicate=True,
            score=1.0,
            matched_id=exact.id,
            matched_topic=exact.topic,
            reason="완전히 동일한 글이 이미 있다",
            detail={"exact": True},
        )

    new_simhash = simhash(text)
    new_vec = vector if vector is not None else embedder.embed(text)

    best = DuplicateCheck(is_duplicate=False, score=0.0)
    for item in candidates(db, exclude_id=exclude_id):
        other_vec = item.embedding if isinstance(item.embedding, list) else None
        # 임베딩 방식이 다르면(차원 불일치) 의미 비교는 건너뛰고 어휘 비교만 한다.
        if other_vec and new_vec and len(other_vec) != len(new_vec):
            other_vec = None
        try:
            other_simhash = int(item.simhash) if item.simhash else None
        except ValueError:
            other_simhash = None

        score, detail = combined_similarity(
            text,
            item.full_text,
            a_vec=new_vec,
            b_vec=other_vec,
            a_simhash=new_simhash,
            b_simhash=other_simhash,
        )
        if score > best.score:
            best = DuplicateCheck(
                is_duplicate=score >= threshold,
                score=round(score, 4),
                matched_id=item.id,
                matched_topic=item.topic,
                reason=(
                    f"기존 글(#{item.id})과 유사도 {score:.2f} (기준 {threshold:.2f})"
                    if score >= threshold
                    else ""
                ),
                detail=detail,
            )
        if best.is_duplicate:
            break

    return best


def fingerprint(text: str, embedder: Embedder | None = None) -> tuple[str, str, list[float] | None, str]:
    """(content_hash, simhash, embedding, embedder_name) 을 만든다."""
    embedder = embedder or build_embedder()
    return content_hash(text), str(simhash(text)), embedder.embed(text), embedder.name
