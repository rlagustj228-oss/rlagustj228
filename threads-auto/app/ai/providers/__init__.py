"""AI 프로바이더 레지스트리.

무료로 쓸 수 있는 것부터 나열한다.
  template   : LLM 미사용. 요금 0원, 인터넷도 불필요.
  ollama     : 내 서버에서 로컬 실행. 요금 0원.
  gemini     : Google 무료 티어.
  groq       : Groq 무료 티어.
  openrouter : ":free" 모델을 쓰면 요금 0원.
  openai     : 유료. 명시적으로 선택해야만 쓰인다.
  mock       : 테스트용.
"""
from __future__ import annotations

from app.ai.providers.base import AIProvider, AIProviderError, GenerationResult
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MockProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.providers.template import TemplateProvider
from app.config import settings

# 유료 과금이 발생할 수 있는 프로바이더
PAID_PROVIDERS = {"openai"}
FREE_PROVIDERS = {"template", "mock", "ollama", "gemini", "groq", "openrouter"}


def build_provider(name: str | None = None) -> AIProvider:
    key = (name or settings.ai_provider or "template").strip().lower()

    if key == "template":
        return TemplateProvider()
    if key == "mock":
        return MockProvider()
    if key == "gemini":
        return GeminiProvider(api_key=settings.gemini_api_key, model=settings.gemini_model)
    if key == "groq":
        return OpenAICompatibleProvider(
            name="groq",
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            is_paid=False,
        )
    if key == "openrouter":
        return OpenAICompatibleProvider(
            name="openrouter",
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            is_paid=not settings.openrouter_model.endswith(":free"),
            extra_headers={
                "HTTP-Referer": settings.public_base_url,
                "X-Title": settings.app_name,
            },
        )
    if key == "ollama":
        return OpenAICompatibleProvider(
            name="ollama",
            base_url=settings.ollama_base_url,
            api_key="ollama",           # 로컬은 키가 필요 없지만 헤더 형식은 맞춘다
            model=settings.ollama_model,
            is_paid=False,
            requires_key=False,
        )
    if key == "openai":
        return OpenAICompatibleProvider(
            name="openai",
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            is_paid=True,
        )

    raise AIProviderError(f"알 수 없는 AI_PROVIDER: {key!r}")


__all__ = [
    "FREE_PROVIDERS",
    "PAID_PROVIDERS",
    "AIProvider",
    "AIProviderError",
    "GeminiProvider",
    "GenerationResult",
    "MockProvider",
    "OpenAICompatibleProvider",
    "TemplateProvider",
    "build_provider",
]
