"""금칙어 / 개인정보 / 사실확인 필요 여부 검사."""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.logging_config import get_logger
from app.models import BannedWord
from app.utils import pii

logger = get_logger("services.moderation")

# 확인되지 않은 사실을 사실처럼 쓰는 위험 표현.
# 이 표현이 있으면 자동 게시하지 않고 사람이 검토하도록 돌린다.
UNVERIFIED_CLAIM_MARKERS = [
    "단독", "속보", "충격", "밝혀졌다", "확인됐다", "드러났다",
    "공식 발표", "확정됐다", "인정했다", "폭로",
]
# 단정적 조언(의료/법률/투자)
RISKY_ASSERTIONS = [
    "무조건", "반드시 오른다", "절대 안 떨어", "100%", "보장한다", "완치", "부작용 없",
]


@dataclass(slots=True)
class ModerationResult:
    ok: bool
    text: str                                  # 개인정보가 제거된 텍스트
    blocked_words: list[str] = field(default_factory=list)
    warned_words: list[str] = field(default_factory=list)
    pii_found: list[str] = field(default_factory=list)
    needs_fact_check: bool = False
    reasons: list[str] = field(default_factory=list)

    @property
    def reason_text(self) -> str:
        return " / ".join(self.reasons)


def load_banned_words(db: Session) -> list[BannedWord]:
    return list(db.execute(select(BannedWord)).scalars().all())


def check(db: Session, text: str, *, requires_source_check: bool = False) -> ModerationResult:
    reasons: list[str] = []

    # 1) 개인정보 자동 제거
    scrubbed, found_pii = pii.scrub(text)
    if found_pii:
        reasons.append(f"개인정보 제거({', '.join(found_pii)})")

    lowered = scrubbed.lower()

    # 2) 금칙어
    blocked: list[str] = []
    warned: list[str] = []
    for bw in load_banned_words(db):
        if bw.word and bw.word.lower() in lowered:
            (blocked if bw.severity == "block" else warned).append(bw.word)
    if blocked:
        reasons.append(f"금칙어 포함: {', '.join(blocked)}")
    if warned:
        reasons.append(f"주의 단어: {', '.join(warned)}")

    # 3) 확인되지 않은 사실 / 단정적 표현
    needs_fact_check = requires_source_check
    hits = [m for m in UNVERIFIED_CLAIM_MARKERS if m in scrubbed]
    if hits:
        needs_fact_check = True
        reasons.append(f"출처 확인 필요 표현: {', '.join(hits)}")
    risky = [m for m in RISKY_ASSERTIONS if m in scrubbed]
    if risky:
        needs_fact_check = True
        reasons.append(f"단정적 표현: {', '.join(risky)}")

    return ModerationResult(
        ok=not blocked,
        text=scrubbed,
        blocked_words=blocked,
        warned_words=warned,
        pii_found=found_pii,
        needs_fact_check=needs_fact_check,
        reasons=reasons,
    )
