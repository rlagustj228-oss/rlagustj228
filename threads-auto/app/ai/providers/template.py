"""LLM 을 전혀 쓰지 않는 규칙 기반 생성기. 요금 0원, 인터넷 불필요.

카테고리에 등록된 소재(topic_seeds)를 뽑아 포맷 뼈대에 채워 넣는다.
문장 조각을 매번 다르게 조합하고, 앞뒤로 변형을 섞어 같은 글이 반복되지 않게 한다.

품질은 당연히 LLM 보다 낮다. 무료 LLM(gemini/groq/ollama) 를 붙이면 훨씬 좋아진다.
이 프로바이더의 목적은 "키가 하나도 없어도 프로그램 전체가 끝까지 동작하게" 하는 것이다.
"""
from __future__ import annotations

import json
import random

from app.ai.prompts import FORMATS_BY_KEY, POST_FORMATS
from app.ai.providers.base import AIProvider, GenerationResult
from app.utils.text import resolve_josa

HOOKS = [
    "요즘 이거 모르고 손해 보는 사람 진짜 많다.",
    "이거 알기 전이랑 후가 완전히 달라졌다.",
    "3년 동안 헛돈 쓴 이유가 여기 있었다.",
    "괜히 어렵게 생각하고 있었다.",
    "이건 진짜 빨리 알수록 이득이다.",
    "몇 번 실패하고 나서야 알게 된 것들.",
    "생각보다 사소한 데서 갈린다.",
    "안 하면 손해라서 그냥 적어둔다.",
]
HOOK_Q = [
    "이거 나만 몰랐던 걸까?",
    "왜 아무도 미리 안 알려줬을까?",
    "그동안 왜 이렇게 힘들게 했을까?",
    "다들 이건 어떻게 하고 있을까?",
    "한 번쯤 이런 생각 안 해봤을까?",
]
HOOK_MYTH = [
    "이거 다들 반대로 알고 있다.",
    "당연한 줄 알았는데 아니었다.",
    "많이들 이렇게 하는데, 사실 아니라고 알려져 있다.",
    "익숙한 방법이 늘 맞는 건 아니었다.",
]
HOOK_STORY = [
    "어제 겪고 나서 바로 정리했다.",
    "작년에 크게 데였다.",
    "처음엔 별거 아닌 줄 알았다.",
    "한 달 해보고 나서 생각이 바뀌었다.",
]
HOOK_CHECK = [
    "하나라도 해당되면 지금 바꿔야 한다.",
    "이 중에 하나라도 있으면 손해 보는 중이다.",
    "체크해보고 하나라도 걸리면 오늘 정리하자.",
]
HOOK_CMP = [
    "같아 보이는데 결과는 완전히 다르다.",
    "둘 다 써봤는데 갈리는 지점이 명확했다.",
    "고민된다면 기준만 잡으면 된다.",
]
HOOK_SAVE = [
    "저장해두면 언젠가 꼭 쓴다.",
    "필요할 때 못 찾으니까 여기 적어둔다.",
    "한 번 정리해두면 계속 써먹는다.",
]
HOOK_EMPATHY = [
    "이 기분 아는 사람 분명 있을 거다.",
    "혼자만 이런 게 아니었으면 좋겠다.",
    "괜히 오늘따라 더 그렇다.",
]
HOOK_NUM = [
    "체감상 한 달에 몇 시간은 아꼈다.",
    "딱 3개만 바꿨는데 차이가 났다.",
    "5분 투자해서 오래 편해졌다.",
    "2주만 해봐도 티가 난다.",
]
# {{을를}} 같은 자리표시자는 resolve_josa 가 받침에 맞춰 바꿔준다.
POINT_TEMPLATES = [
    "{seed}부터 점검한다",
    "{seed} 기준을 하나 정해둔다",
    "{seed}{{은는}} 미루면 더 커진다",
    "{seed}만 정리해도 체감이 다르다",
    "{seed}, 이건 습관으로 만든다",
    "{seed} 한 번에 몰아서 처리한다",
    "{seed}{{은는}} 기록으로 남긴다",
    "{seed}{{을를}} 눈에 보이는 곳에 둔다",
    "{seed}, 딱 한 번만 제대로 해두면 끝난다",
    "{seed}{{이가}} 생각보다 크게 작용한다",
]
CLOSINGS = [
    "복잡하게 할 필요 없다. 하나만 골라서 오늘 해보면 된다.",
    "전부 다 할 필요는 없다. 제일 걸리는 것 하나면 충분하다.",
    "작게 시작해야 오래 간다.",
    "완벽하게 말고, 일단 한 번만 해보는 게 낫다.",
    "이 정도만 챙겨도 훨씬 편해진다.",
]
CTAS = [
    "다들 어떻게 하고 있는지 궁금하다.",
    "혹시 더 좋은 방법 있으면 알려달라.",
    "이거 말고 또 뭐가 있을까?",
    "해본 사람 있으면 후기 좀.",
    "나만 이런 건 아니겠지?",
    "댓글로 각자 방법 공유해보자.",
]
EMOJIS = ["", "", "", "✅", "💡", "📌", "🙂"]

DEFAULT_SEEDS = [
    "쓰지 않는 구독 정리",
    "알림 정리",
    "지출 기록",
    "주간 계획",
    "정리 습관",
    "휴대폰 저장공간",
]


def _seeds_from_context(context: dict | None) -> list[str]:
    raw = ((context or {}).get("topic_seeds") or "").replace("\n", "/")
    seeds = [s.strip() for s in raw.split("/") if s.strip()]
    return seeds or DEFAULT_SEEDS


class TemplateProvider(AIProvider):
    name = "template"
    model = "rule-based"
    is_paid = False
    calls_remote_api = False

    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()

    def health(self) -> tuple[bool, str]:
        return True, "ok (외부 호출 없음, 요금 0원)"

    def generate(
        self,
        *,
        system: str,
        user: str,
        temperature: float = 0.9,
        context: dict | None = None,
    ) -> GenerationResult:
        ctx = context or {}
        rng = self.rng

        fmt_key = ctx.get("format_key") or rng.choice(POST_FORMATS).key
        fmt = FORMATS_BY_KEY.get(fmt_key, POST_FORMATS[0])

        seeds = _seeds_from_context(ctx)
        rng.shuffle(seeds)
        picked = (seeds * 3)[:3]

        used_points: list[str] = []
        pool = POINT_TEMPLATES[:]
        rng.shuffle(pool)
        for i, seed in enumerate(picked):
            used_points.append(pool[i % len(pool)].format(seed=seed))

        values = {
            "hook": rng.choice(HOOKS),
            "hook_q": rng.choice(HOOK_Q),
            "hook_myth": rng.choice(HOOK_MYTH),
            "hook_story": rng.choice(HOOK_STORY),
            "hook_check": rng.choice(HOOK_CHECK),
            "hook_cmp": rng.choice(HOOK_CMP),
            "hook_save": rng.choice(HOOK_SAVE),
            "hook_empathy": rng.choice(HOOK_EMPATHY),
            "hook_num": rng.choice(HOOK_NUM),
            "p1": used_points[0],
            "p2": used_points[1],
            "p3": used_points[2],
            "closing": rng.choice(CLOSINGS),
            "cta": rng.choice(CTAS),
        }

        lines: list[str] = []
        for line in fmt.skeleton:
            try:
                lines.append(line.format(**values))
            except KeyError:
                lines.append(line)
        body = resolve_josa("\n".join(lines).strip())

        emoji = rng.choice(EMOJIS)
        if emoji:
            body = f"{emoji} {body}"

        category = ctx.get("category") or "생활 정보"
        topic = f"{category} - {picked[0]}"
        tags = [category.replace(" ", ""), picked[0].split()[0], "정보"]

        payload = {
            "topic": topic,
            "body": body,
            "hashtags": tags[:3],
            "needs_fact_check": bool(ctx.get("requires_source_check")),
        }
        return GenerationResult(
            text=json.dumps(payload, ensure_ascii=False),
            provider=self.name,
            model=self.model,
            is_paid=False,
            raw={"format": fmt.key},
        )
