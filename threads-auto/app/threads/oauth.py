"""Threads OAuth 2.0 흐름.

1) 사용자를 authorize URL 로 보낸다
     GET  https://threads.net/oauth/authorize
          ?client_id=...&redirect_uri=...&scope=...&response_type=code&state=...
2) redirect_uri 로 돌아온 code 를 단기 토큰으로 교환한다 (약 1시간)
     POST https://graph.threads.net/oauth/access_token
3) 단기 토큰을 장기 토큰으로 교환한다 (60일)
     GET  https://graph.threads.net/access_token?grant_type=th_exchange_token
4) 만료 전에 갱신한다 (최소 24시간 이상 사용된 토큰만 갱신 가능)
     GET  https://graph.threads.net/refresh_access_token?grant_type=th_refresh_token
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx

from app.config import settings
from app.logging_config import get_logger
from app.threads import errors as E

logger = get_logger("threads.oauth")


@dataclass(slots=True)
class TokenBundle:
    access_token: str
    user_id: str = ""
    expires_in: int = 0
    token_type: str = "bearer"

    @property
    def expires_at(self) -> datetime | None:
        if not self.expires_in:
            return None
        return datetime.now(timezone.utc) + timedelta(seconds=self.expires_in)


def _oauth_root() -> str:
    """OAuth 토큰 엔드포인트는 버전 경로가 붙지 않는다."""
    return settings.threads_graph_base.rstrip("/")


def build_authorize_url(state: str, *, redirect_uri: str | None = None) -> str:
    params = {
        "client_id": settings.threads_app_id,
        "redirect_uri": redirect_uri or settings.oauth_redirect_uri,
        "scope": ",".join(settings.scope_list),
        "response_type": "code",
        "state": state,
    }
    return f"{settings.threads_auth_base.rstrip('/')}/oauth/authorize?{urlencode(params)}"


def _post(url: str, data: dict) -> dict:
    try:
        resp = httpx.post(url, data=data, timeout=settings.threads_http_timeout)
    except httpx.HTTPError as exc:
        raise E.ThreadsTransientError(f"OAuth 네트워크 오류: {exc}", endpoint=url) from exc
    return _handle(resp, url)


def _get(url: str, params: dict) -> dict:
    try:
        resp = httpx.get(url, params=params, timeout=settings.threads_http_timeout)
    except httpx.HTTPError as exc:
        raise E.ThreadsTransientError(f"OAuth 네트워크 오류: {exc}", endpoint=url) from exc
    return _handle(resp, url)


def _handle(resp: httpx.Response, url: str) -> dict:
    try:
        payload = resp.json()
    except (json.JSONDecodeError, ValueError):
        payload = {}
    if resp.status_code >= 400 or "error" in payload or "error_message" in payload:
        err = payload.get("error", {}) if isinstance(payload.get("error"), dict) else {}
        message = (
            err.get("message")
            or payload.get("error_message")
            or payload.get("error_description")
            or f"HTTP {resp.status_code}"
        )
        raise E.classify(
            http_status=resp.status_code,
            code=err.get("code") or payload.get("error_type"),
            subcode=err.get("error_subcode"),
            message=f"OAuth 실패: {message}",
            body=resp.text[:1000],
            endpoint=url,
        )
    return payload


def exchange_code_for_short_token(code: str, *, redirect_uri: str | None = None) -> TokenBundle:
    """인가 코드 → 단기 액세스 토큰(약 1시간)."""
    payload = _post(
        f"{_oauth_root()}/oauth/access_token",
        {
            "client_id": settings.threads_app_id,
            "client_secret": settings.threads_app_secret,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri or settings.oauth_redirect_uri,
            "code": code,
        },
    )
    return TokenBundle(
        access_token=str(payload.get("access_token", "")),
        user_id=str(payload.get("user_id", "")),
        expires_in=int(payload.get("expires_in") or 3600),
    )


def exchange_for_long_lived(short_token: str) -> TokenBundle:
    """단기 토큰 → 장기 토큰(60일)."""
    payload = _get(
        f"{_oauth_root()}/access_token",
        {
            "grant_type": "th_exchange_token",
            "client_secret": settings.threads_app_secret,
            "access_token": short_token,
        },
    )
    return TokenBundle(
        access_token=str(payload.get("access_token", "")),
        expires_in=int(payload.get("expires_in") or 60 * 24 * 3600),
        token_type=str(payload.get("token_type") or "bearer"),
    )


def refresh_long_lived(long_token: str) -> TokenBundle:
    """장기 토큰 갱신. 만료된 뒤에는 갱신할 수 없으므로 미리 돌려야 한다."""
    payload = _get(
        f"{_oauth_root()}/refresh_access_token",
        {"grant_type": "th_refresh_token", "access_token": long_token},
    )
    return TokenBundle(
        access_token=str(payload.get("access_token", "")),
        expires_in=int(payload.get("expires_in") or 60 * 24 * 3600),
        token_type=str(payload.get("token_type") or "bearer"),
    )
