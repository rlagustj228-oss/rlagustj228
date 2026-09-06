"""AI 프로바이더 공통 인터페이스."""
from __future__ import annotations

import abc
from dataclasses import dataclass, field


class AIProviderError(Exception):
    """프로바이더 호출 실패. 재시도 가능 여부를 함께 들고 다닌다."""

    def __init__(self, message: str, *, retryable: bool = False, status: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.retryable = retryable
        self.status = status


@dataclass(slots=True)
class GenerationResult:
    text: str
    provider: str
    model: str
    is_paid: bool = False
    raw: dict = field(default_factory=dict)


class AIProvider(abc.ABC):
    name: str = "base"
    model: str = ""
    is_paid: bool = False
    #  LLM 을 실제로 호출하는지(=쿼터를 소모하는지)
    calls_remote_api: bool = True

    @abc.abstractmethod
    def generate(
        self,
        *,
        system: str,
        user: str,
        temperature: float = 0.9,
        context: dict | None = None,
    ) -> GenerationResult:
        """context 는 template 프로바이더처럼 구조화된 입력이 필요한 구현만 사용한다."""

    def health(self) -> tuple[bool, str]:
        """설정이 갖춰졌는지 간단 점검. (정상여부, 메시지)"""
        return True, "ok"

    def describe(self) -> dict:
        return {
            "provider": self.name,
            "model": self.model,
            "is_paid": self.is_paid,
            "calls_remote_api": self.calls_remote_api,
        }
