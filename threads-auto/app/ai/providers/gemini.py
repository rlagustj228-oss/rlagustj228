"""Google Gemini 프로바이더 (무료 티어).

키 발급: https://aistudio.google.com/apikey
generateContent REST 엔드포인트를 직접 호출하므로 SDK 의존성이 없다.
"""
from __future__ import annotations

import json

import httpx

from app.ai.providers.base import AIProvider, AIProviderError, GenerationResult
from app.config import settings

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider(AIProvider):
    is_paid = False  # 무료 티어 범위 내 사용을 전제로 한다

    def __init__(self, *, api_key: str, model: str, timeout: int | None = None) -> None:
        self.name = "gemini"
        self.api_key = api_key or ""
        self.model = model or "gemini-2.0-flash"
        self.timeout = timeout or settings.ai_timeout

    def health(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, "gemini: GEMINI_API_KEY 가 설정되지 않았다."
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

        url = f"{API_ROOT}/models/{self.model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": 900,
                "responseMimeType": "application/json",
            },
        }

        try:
            resp = httpx.post(
                url,
                headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
                json=payload,
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise AIProviderError(f"gemini 응답 시간 초과: {exc}", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"gemini 네트워크 오류: {exc}", retryable=True) from exc

        if resp.status_code in (401, 403):
            raise AIProviderError(
                "gemini 인증 실패. GEMINI_API_KEY 를 확인한다.",
                retryable=False,
                status=resp.status_code,
            )
        if resp.status_code == 429:
            raise AIProviderError(
                "gemini 무료 쿼터 초과(429). 잠시 후 재시도한다.", retryable=True, status=429
            )
        if resp.status_code >= 500:
            raise AIProviderError(
                f"gemini 서버 오류({resp.status_code})", retryable=True, status=resp.status_code
            )
        if resp.status_code >= 400:
            raise AIProviderError(
                f"gemini 요청 오류({resp.status_code}): {resp.text[:300]}",
                retryable=False,
                status=resp.status_code,
            )

        try:
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                # 안전 필터로 막힌 경우
                reason = (data.get("promptFeedback") or {}).get("blockReason", "unknown")
                raise AIProviderError(
                    f"gemini 가 응답을 생성하지 않았다(사유: {reason}).", retryable=True
                )
            parts = candidates[0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
        except AIProviderError:
            raise
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise AIProviderError(
                f"gemini 응답 파싱 실패: {resp.text[:300]}", retryable=True
            ) from exc

        return GenerationResult(
            text=text,
            provider=self.name,
            model=self.model,
            is_paid=False,
            raw={"usage": data.get("usageMetadata", {})},
        )
