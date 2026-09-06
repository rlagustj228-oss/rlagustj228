"""AI 콘텐츠 생성기.

주제 선택 → 프롬프트 구성 → 프로바이더 호출 → JSON 파싱 까지 담당한다.
검사(금칙어/중복/품질)와 큐 등록은 services/pipeline.py 가 맡는다.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.prompts import (
    DEFAULT_SYSTEM_PROMPT,
    DEFAULT_USER_PROMPT,
    POST_FORMATS,
    PostFormat,
)
from app.ai.providers import build_provider
from app.ai.providers.base import AIProvider, AIProviderError
from app.config import settings
from app.logging_config import get_logger
from app.models import AIGenerationLog, Category, ContentItem
from app.utils.text import extract_hashtags, strip_hashtags

logger = get_logger("ai.generator")

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)
_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$", re.MULTILINE)


class GenerationError(Exception):
    pass


@dataclass(slots=True)
class Draft:
    topic: str
    body: str
    hashtags: list[str] = field(default_factory=list)
    needs_fact_check: bool = False
    category_id: int | None = None
    category_name: str = ""
    format_key: str = ""
    format_name: str = ""
    provider: str = ""
    model: str = ""
    is_paid: bool = False
    duration_ms: int = 0
    raw_output: str = ""


# --------------------------------------------------------------------------- #
# 주제 선택
# --------------------------------------------------------------------------- #
def pick_category(db: Session, *, rng: random.Random | None = None) -> Category | None:
    """활성 카테고리를 가중치에 따라 하나 고른다."""
    rng = rng or random
    cats = db.execute(select(Category).where(Category.is_active.is_(True))).scalars().all()
    if not cats:
        return None
    weights = [max(1, c.weight) for c in cats]
    return rng.choices(cats, weights=weights, k=1)[0]


def pick_format(db: Session, *, rng: random.Random | None = None) -> PostFormat:
    """최근에 많이 쓴 포맷의 가중치를 낮춰 같은 형식이 반복되지 않게 한다."""
    rng = rng or random
    since = datetime.now(timezone.utc) - timedelta(days=3)
    rows = db.execute(
        select(ContentItem.format_name, func.count(ContentItem.id))
        .where(ContentItem.created_at >= since)
        .group_by(ContentItem.format_name)
    ).all()
    recent = {k: v for k, v in rows if k}
    weights = []
    for fmt in POST_FORMATS:
        used = recent.get(fmt.key, 0)
        weights.append(max(1, fmt.weight - used * 3))
    return rng.choices(POST_FORMATS, weights=weights, k=1)[0]


def recent_topics(db: Session, limit: int = 25) -> list[str]:
    rows = db.execute(
        select(ContentItem.topic)
        .where(ContentItem.topic != "")
        .order_by(ContentItem.created_at.desc())
        .limit(limit)
    ).scalars().all()
    return [t for t in rows if t]


# --------------------------------------------------------------------------- #
# 프롬프트
# --------------------------------------------------------------------------- #
def load_prompt(db: Session) -> tuple[str, str]:
    """DB 에 저장된 프롬프트를 우선 사용한다(관리자 페이지에서 수정 가능)."""
    from app.models import PromptTemplate

    tpl = db.execute(
        select(PromptTemplate).where(PromptTemplate.name == "default")
    ).scalars().first()
    if tpl and tpl.system_prompt and tpl.user_prompt:
        return tpl.system_prompt, tpl.user_prompt
    return DEFAULT_SYSTEM_PROMPT, DEFAULT_USER_PROMPT


def build_user_prompt(
    template: str,
    *,
    category: Category | None,
    fmt: PostFormat,
    seeds: str,
    recents: list[str],
) -> str:
    return template.format(
        category=category.name if category else "일반",
        category_hint=(category.prompt_hint if category else "") or "(추가 지시 없음)",
        format_name=fmt.name,
        format_guide=fmt.guide,
        topic_seed=seeds or "(자유 주제)",
        recent_topics="\n".join(f"- {t}" for t in recents) or "- (없음)",
    )


# --------------------------------------------------------------------------- #
# 응답 파싱
# --------------------------------------------------------------------------- #
def parse_output(text: str) -> dict:
    """LLM 이 코드펜스나 잡담을 붙여도 JSON 을 뽑아낸다."""
    if not text or not text.strip():
        raise GenerationError("AI 응답이 비어 있다.")

    cleaned = _FENCE_RE.sub("", text.strip()).strip()
    candidates = [cleaned]
    m = _JSON_BLOCK_RE.search(cleaned)
    if m:
        candidates.append(m.group(0))

    for cand in candidates:
        try:
            data = json.loads(cand)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, dict) and data.get("body"):
            return data

    # JSON 을 못 만들면 본문 전체를 body 로 취급한다(모델이 형식을 무시한 경우).
    body = cleaned
    tags = extract_hashtags(body)
    return {
        "topic": body.splitlines()[0][:60] if body else "",
        "body": strip_hashtags(body) if tags else body,
        "hashtags": tags,
        "needs_fact_check": False,
    }


def normalize_draft(data: dict) -> tuple[str, str, list[str], bool]:
    body = str(data.get("body") or "").strip()
    body = body.replace("\\n", "\n")
    topic = str(data.get("topic") or "").strip()[:250]

    raw_tags = data.get("hashtags") or []
    if isinstance(raw_tags, str):
        raw_tags = [t for t in re.split(r"[,\s]+", raw_tags) if t]
    tags: list[str] = []
    for t in raw_tags:
        t = str(t).strip().lstrip("#")
        t = re.sub(r"[^0-9A-Za-z가-힣_]", "", t)
        if t and t not in tags:
            tags.append(t)
    # 본문에 이미 들어간 해시태그도 흡수한다
    for t in extract_hashtags(body):
        if t not in tags:
            tags.append(t)
    body = strip_hashtags(body).strip()

    needs_fact_check = bool(data.get("needs_fact_check"))
    return topic, body, tags[:5], needs_fact_check


# --------------------------------------------------------------------------- #
# 생성기
# --------------------------------------------------------------------------- #
class ContentGenerator:
    def __init__(self, db: Session, provider: AIProvider | None = None) -> None:
        self.db = db
        self.provider = provider or build_provider()

    def daily_call_count(self) -> int:
        from app.utils.timeutil import day_bounds, now

        start, end = day_bounds(now().date())
        return int(
            self.db.execute(
                select(func.count(AIGenerationLog.id)).where(
                    AIGenerationLog.created_at >= start, AIGenerationLog.created_at < end
                )
            ).scalar_one()
        )

    def _check_daily_limit(self) -> None:
        limit = settings.ai_daily_call_limit
        if limit and self.provider.calls_remote_api and self.daily_call_count() >= limit:
            raise GenerationError(
                f"오늘의 AI 호출 상한({limit}회)에 도달했다. "
                "무료 쿼터 보호를 위해 생성을 멈춘다. AI_DAILY_CALL_LIMIT 로 조정할 수 있다."
            )

    def generate(self, *, category: Category | None = None, rng: random.Random | None = None) -> Draft:
        rng = rng or random
        self._check_daily_limit()

        category = category or pick_category(self.db)
        fmt = pick_format(self.db, rng=rng)
        system, user_tpl = load_prompt(self.db)
        seeds = (category.topic_seeds if category else "") or ""
        user = build_user_prompt(
            user_tpl, category=category, fmt=fmt, seeds=seeds, recents=recent_topics(self.db)
        )

        context = {
            "category": category.name if category else "",
            "category_id": category.id if category else None,
            "topic_seeds": seeds,
            "format_key": fmt.key,
            "requires_source_check": bool(category and category.requires_source_check),
        }

        started = datetime.now(timezone.utc)
        try:
            result = self.provider.generate(
                system=system,
                user=user,
                temperature=settings.ai_temperature,
                context=context,
            )
        except AIProviderError as exc:
            self._log(
                category=category, provider=self.provider.name, model=self.provider.model,
                is_paid=self.provider.is_paid, prompt=user, output="", started=started,
                success=False, error=str(exc),
            )
            raise GenerationError(f"AI 생성 실패: {exc}") from exc

        duration_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
        data = parse_output(result.text)
        topic, body, tags, needs_fact_check = normalize_draft(data)
        if not body:
            self._log(
                category=category, provider=result.provider, model=result.model,
                is_paid=result.is_paid, prompt=user, output=result.text, started=started,
                success=False, error="본문이 비어 있다.",
            )
            raise GenerationError("AI 가 본문을 만들지 못했다.")

        if category and category.requires_source_check:
            needs_fact_check = True

        self._log(
            category=category, provider=result.provider, model=result.model,
            is_paid=result.is_paid, prompt=user, output=result.text, started=started, success=True,
        )

        return Draft(
            topic=topic or (body.splitlines()[0][:60] if body else ""),
            body=body,
            hashtags=tags,
            needs_fact_check=needs_fact_check,
            category_id=category.id if category else None,
            category_name=category.name if category else "",
            format_key=fmt.key,
            format_name=fmt.name,
            provider=result.provider,
            model=result.model,
            is_paid=result.is_paid,
            duration_ms=duration_ms,
            raw_output=result.text,
        )

    def _log(
        self,
        *,
        category: Category | None,
        provider: str,
        model: str,
        is_paid: bool,
        prompt: str,
        output: str,
        started: datetime,
        success: bool,
        error: str | None = None,
    ) -> None:
        finished = datetime.now(timezone.utc)
        self.db.add(
            AIGenerationLog(
                category_name=category.name if category else "",
                provider=provider,
                model=model,
                is_paid=is_paid,
                prompt_preview=prompt[:2000],
                output_text=output[:4000],
                started_at=started,
                finished_at=finished,
                duration_ms=int((finished - started).total_seconds() * 1000),
                success=success,
                error_message=error,
            )
        )
        self.db.flush()
