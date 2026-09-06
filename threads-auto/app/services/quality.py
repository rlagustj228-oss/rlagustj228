"""글 품질 검사. Threads 스타일 규칙을 얼마나 지켰는지 점수화한다."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.utils.text import count_emoji, sentence_split

# 이런 표현이 들어가면 AI 티가 난다.
AI_SMELL = [
    "에 대해 알아보", "결론적으로", "이상으로", "함께 살펴보", "여러분",
    "라고 할 수 있습니다", "본 글에서는", "다음과 같습니다", "요약하자면",
    "중요한 점은", "정리하자면", "먼저,", "마지막으로,",
]
CTA_HINTS = ["?", "궁금", "댓글", "알려줘", "알려달라", "공유", "어떻게", "있을까", "해봤"]

MIN_LEN = 60
MAX_LEN = 480          # Threads 본문 상한은 500자다. 해시태그 여유를 남긴다.
HARD_MAX_LEN = 500
MAX_SENTENCE_LEN = 90
MAX_EMOJI = 5


@dataclass(slots=True)
class QualityResult:
    ok: bool
    score: float
    issues: list[str] = field(default_factory=list)
    report: dict = field(default_factory=dict)

    @property
    def issue_text(self) -> str:
        return " / ".join(self.issues)


def evaluate(body: str, hashtags: list[str] | None = None) -> QualityResult:
    hashtags = hashtags or []
    issues: list[str] = []
    score = 100.0

    text = (body or "").strip()
    length = len(text)
    tag_len = sum(len(t) + 2 for t in hashtags)
    total_len = length + tag_len

    # 1) 길이
    if length < MIN_LEN:
        issues.append(f"너무 짧다({length}자)")
        score -= 40
    if total_len > HARD_MAX_LEN:
        issues.append(f"Threads 500자 제한 초과({total_len}자)")
        score -= 50
    elif length > MAX_LEN:
        issues.append(f"권장 길이 초과({length}자)")
        score -= 10

    # 2) 첫 문장 후킹
    lines = [ln for ln in text.splitlines() if ln.strip()]
    first = lines[0].strip() if lines else ""
    if len(first) > 60:
        issues.append("첫 문장이 길다(후킹 약화)")
        score -= 10
    if not first:
        issues.append("첫 문장이 없다")
        score -= 30

    # 3) 문장 길이
    sentences = sentence_split(text)
    long_sentences = [s for s in sentences if len(s) > MAX_SENTENCE_LEN]
    if long_sentences:
        issues.append(f"긴 문장 {len(long_sentences)}개")
        score -= 5 * len(long_sentences)

    # 4) AI 티
    smells = [w for w in AI_SMELL if w in text]
    if smells:
        issues.append(f"AI 표현: {', '.join(smells[:3])}")
        score -= 12 * len(smells)

    # 5) 이모지 과다
    emojis = count_emoji(text)
    if emojis > MAX_EMOJI:
        issues.append(f"이모지 과다({emojis}개)")
        score -= 10

    # 6) 줄바꿈 (모바일 가독성)
    if length > 150 and "\n" not in text:
        issues.append("줄바꿈이 없어 모바일에서 읽기 어렵다")
        score -= 15

    # 7) 반복 표현
    words = [w for w in text.split() if len(w) >= 3]
    if words:
        most = max(set(words), key=words.count)
        if words.count(most) >= 4:
            issues.append(f"'{most}' 반복 {words.count(most)}회")
            score -= 10

    # 8) 댓글 유도
    tail = text[-120:]
    if not any(h in tail for h in CTA_HINTS):
        issues.append("댓글 유도 문장이 없다")
        score -= 8

    score = max(0.0, min(100.0, score))
    report = {
        "length": length,
        "total_length": total_len,
        "sentences": len(sentences),
        "long_sentences": len(long_sentences),
        "emoji": emojis,
        "ai_smell": smells,
        "hashtags": len(hashtags),
    }
    # 60점 미만이거나 하드 제한을 넘으면 폐기한다.
    ok = score >= 60 and total_len <= HARD_MAX_LEN and length >= MIN_LEN
    return QualityResult(ok=ok, score=round(score, 1), issues=issues, report=report)
