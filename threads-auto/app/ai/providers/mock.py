"""테스트용 더미 프로바이더. 호출할 때마다 유일한 본문을 돌려준다."""
from __future__ import annotations

import itertools
import json

from app.ai.providers.base import AIProvider, GenerationResult


class MockProvider(AIProvider):
    name = "mock"
    model = "mock-1"
    is_paid = False
    calls_remote_api = False

    def __init__(self, texts: list[str] | None = None) -> None:
        self._counter = itertools.count(1)
        self._texts = list(texts or [])

    def generate(
        self,
        *,
        system: str,
        user: str,
        temperature: float = 0.9,
        context: dict | None = None,
    ) -> GenerationResult:
        if self._texts:
            body = self._texts.pop(0)
        else:
            n = next(self._counter)
            body = (
                f"목업 후킹 문장 {n}.\n\n"
                f"1. 첫 번째 포인트 {n}\n"
                f"2. 두 번째 포인트 {n}\n"
                f"3. 세 번째 포인트 {n}\n\n"
                f"이건 저장해두면 좋다.\n다들 어떻게 하고 있는지 궁금하다."
            )
        payload = {
            "topic": f"목업 소재 {body[:12]}",
            "body": body,
            "hashtags": ["테스트", "목업"],
            "needs_fact_check": False,
        }
        return GenerationResult(
            text=json.dumps(payload, ensure_ascii=False),
            provider=self.name,
            model=self.model,
        )
