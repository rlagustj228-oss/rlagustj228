"""OpenAI 호환 /chat/completions 프로바이더.

같은 코드로 아래를 모두 지원한다.
  - Groq        (무료 티어)
  - OpenRouter  (":free" 모델은 무료)
  - Ollama      (로컬, 무료)
  - OpenAI      (유료)
"""
from __future__ import annotations

import json

import httpx

from app.ai.providers.base import AIProvider, AIProviderError, GenerationResult
from app.config import settings
from app.logging_config import get_logger

logger = get_logger("ai.openai_compatible")


class OpenAICompatibleProvider(AIProvider):
    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        is_paid: bool = False,
        requires_key: bool = True,
        extra_headers: dict[str, str] | None = None,
        timeout: int | None = None,
    ) -> None:
        self.name = name
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.model = model
        self.is_paid = is_paid
        self.requires_key = requires_key
        self.extra_headers = extra_headers or {}
        self.timeout = timeout or settings.ai_timeout

    def health(self) -> tuple[bool, str]:
        if not self.base_url:
            return False, f"{self.name}: base_url 이 비어 있다."
        if self.requires_key and not self.api_key:
            return False, f"{self.name}: API 키가 설정되지 않았다(.env 확인)."
        return True, "ok"

    def generate(
        self,
        *,
        system: str,
        user: str,
        temperature: float = 0.9,
        context: dict | None = None,
    ) -> GenerationResult:
        ok, msg = self.health()
        if not ok:
            raise AIProviderError(msg, retryable=False)

        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": 900,
        }

        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise AIProviderError(f"{self.name} 응답 시간 초과: {exc}", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"{self.name} 네트워크 오류: {exc}", retryable=True) from exc

        if resp.status_code == 401:
            raise AIProviderError(
                f"{self.name} 인증 실패(401). API 키를 확인한다.", retryable=False, status=401
            )
        if resp.status_code == 429:
            raise AIProviderError(
                f"{self.name} 호출 한도 초과(429). 무료 티어 쿼터를 넘었을 수 있다.",
                retryable=True,
                status=429,
            )
        if resp.status_code >= 500:
            raise AIProviderError(
                f"{self.name} 서버 오류({resp.status_code})", retryable=True, status=resp.status_code
            )
        if resp.status_code >= 400:
            raise AIProviderError(
                f"{self.name} 요청 오류({resp.status_code}): {resp.text[:300]}",
                retryable=False,
                status=resp.status_code,
            )

        try:
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise AIProviderError(
                f"{self.name} 응답 파싱 실패: {resp.text[:300]}", retryable=True
            ) from exc

        return GenerationResult(
            text=text or "",
            provider=self.name,
            model=self.model,
            is_paid=self.is_paid,
            raw={"usage": data.get("usage", {})},
        )
