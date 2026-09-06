"""Threads Graph API 클라이언트.

공식 문서(https://developers.facebook.com/docs/threads) 기준으로만 구현한다.
존재하지 않는 엔드포인트는 만들지 않는다.

지원 여부 요약
--------------
지원함
  - GET  /me                                     프로필 조회
  - POST /{user-id}/threads                      미디어 컨테이너 생성 (TEXT/IMAGE/VIDEO/CAROUSEL)
  - POST /{user-id}/threads_publish              컨테이너 발행
  - GET  /{media-id}                             단일 게시물 조회
  - GET  /{user-id}/threads                      내 게시물 목록
  - GET  /{user-id}/threads_publishing_limit     게시/삭제 쿼터 조회
  - DELETE /{media-id}                           게시물 삭제 (threads_delete 권한, 100회/24h)
지원하지 않음
  - 게시물 "수정"  → 공식 API 에 수정 엔드포인트가 없다.
                     이 프로그램은 삭제 후 재게시(replace)로 대체한다.
  - 예약 게시      → Threads 서버에 예약을 맡길 수 없다.
                     이 프로그램의 스케줄러가 시간을 맞춰 직접 호출한다.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import settings
from app.logging_config import get_logger
from app.threads import errors as E
from app.utils.crypto import mask_secret

logger = get_logger("threads.client")

DEFAULT_MEDIA_FIELDS = (
    "id,media_product_type,media_type,text,permalink,timestamp,username,shortcode,is_quote_post"
)
DEFAULT_USER_FIELDS = "id,username,threads_profile_picture_url,threads_biography"

# 미디어 컨테이너 생성 시 Threads API 가 받는 media_type 값
CONTAINER_TEXT = "TEXT"
CONTAINER_IMAGE = "IMAGE"
CONTAINER_VIDEO = "VIDEO"
CONTAINER_CAROUSEL = "CAROUSEL"


class CallRecord(dict):
    """API 호출 1회의 상세. PostLog 로 그대로 저장한다."""


class ThreadsClient:
    def __init__(
        self,
        access_token: str,
        *,
        user_id: str = "",
        base_url: str | None = None,
        timeout: int | None = None,
        on_call: Callable[[CallRecord], None] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.access_token = access_token
        self.user_id = user_id
        self.base_url = (base_url or settings.graph_url).rstrip("/")
        self.timeout = timeout or settings.threads_http_timeout
        self.on_call = on_call
        self._client = client
        self._owns_client = client is None
        self.last_usage_header: str | None = None

    # ------------------------------------------------------------------ #
    # 내부
    # ------------------------------------------------------------------ #
    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout, follow_redirects=True)
        return self._client

    def close(self) -> None:
        if self._client is not None and self._owns_client:
            self._client.close()
            self._client = None

    def __enter__(self) -> ThreadsClient:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @staticmethod
    def _mask(payload: dict[str, Any]) -> dict[str, Any]:
        out = dict(payload)
        if "access_token" in out:
            out["access_token"] = mask_secret(str(out["access_token"]))
        return out

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        action: str = "",
        content_id: int | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        params = dict(params or {})
        data = dict(data or {})
        # Threads API 는 access_token 을 쿼리스트링/폼 어느 쪽으로도 받는다.
        if method.upper() in ("POST", "DELETE"):
            data.setdefault("access_token", self.access_token)
        else:
            params.setdefault("access_token", self.access_token)

        started = datetime.now(timezone.utc)
        t0 = time.perf_counter()
        record = CallRecord(
            action=action,
            endpoint=f"{method.upper()} {url}",
            request_at=started,
            request_payload={
                "params": self._mask(params),
                "data": self._mask(data),
            },
            content_id=content_id,
        )

        try:
            resp = self._http().request(
                method.upper(),
                url,
                params=params or None,
                data=data or None,
            )
        except httpx.TimeoutException as exc:
            record.update(
                success=False, http_status=None, response_body=f"timeout: {exc}",
                error_code="TIMEOUT", error_message=str(exc),
                response_at=datetime.now(timezone.utc),
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )
            self._emit(record)
            raise E.ThreadsTransientError(
                f"Threads API 응답 시간 초과: {exc}", endpoint=url
            ) from exc
        except httpx.HTTPError as exc:
            record.update(
                success=False, http_status=None, response_body=f"network: {exc}",
                error_code="NETWORK", error_message=str(exc),
                response_at=datetime.now(timezone.utc),
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )
            self._emit(record)
            raise E.ThreadsTransientError(
                f"Threads API 네트워크 오류: {exc}", endpoint=url
            ) from exc

        duration_ms = int((time.perf_counter() - t0) * 1000)
        raw = resp.text
        self.last_usage_header = resp.headers.get("X-Business-Use-Case-Usage")

        try:
            payload = resp.json()
        except (json.JSONDecodeError, ValueError):
            payload = {}

        record.update(
            http_status=resp.status_code,
            response_at=datetime.now(timezone.utc),
            duration_ms=duration_ms,
            response_body=raw[:4000],
        )

        if resp.status_code >= 400 or (isinstance(payload, dict) and "error" in payload):
            err = (payload or {}).get("error", {}) if isinstance(payload, dict) else {}
            message = err.get("message") or f"HTTP {resp.status_code}"
            exc = E.classify(
                http_status=resp.status_code,
                code=err.get("code"),
                subcode=err.get("error_subcode"),
                message=message,
                body=raw[:2000],
                endpoint=url,
            )
            record.update(
                success=False,
                error_code=str(err.get("code") or resp.status_code),
                error_subcode=str(err.get("error_subcode") or "") or None,
                error_message=message,
            )
            self._emit(record)
            logger.warning("Threads API 오류 %s %s -> %s", method, url, exc)
            raise exc

        record.update(success=True)
        if isinstance(payload, dict) and "id" in payload:
            record["threads_media_id"] = str(payload["id"])
        self._emit(record)
        return payload if isinstance(payload, dict) else {"data": payload}

    def _emit(self, record: CallRecord) -> None:
        if self.on_call:
            try:
                self.on_call(record)
            except Exception:  # 로깅 실패가 게시를 막으면 안 된다
                logger.exception("호출 로그 기록 실패")

    # ------------------------------------------------------------------ #
    # 공식 지원 엔드포인트
    # ------------------------------------------------------------------ #
    def get_me(self, fields: str = DEFAULT_USER_FIELDS) -> dict[str, Any]:
        """GET /me — 토큰 유효성 확인 및 사용자 ID 조회."""
        return self._request("GET", "/me", params={"fields": fields}, action="FETCH")

    def create_container(
        self,
        *,
        text: str | None = None,
        media_type: str = CONTAINER_TEXT,
        image_url: str | None = None,
        video_url: str | None = None,
        link_attachment: str | None = None,
        reply_to_id: str | None = None,
        reply_control: str | None = None,
        alt_text: str | None = None,
        children: list[str] | None = None,
        is_carousel_item: bool = False,
        user_id: str | None = None,
        content_id: int | None = None,
    ) -> str:
        """POST /{user-id}/threads — 미디어 컨테이너 생성. creation_id 를 돌려준다.

        link_attachment 는 media_type=TEXT 인 경우에만 유효하다(공식 제약).
        """
        uid = user_id or self.user_id
        if not uid:
            raise E.ThreadsPermanentError("Threads user id 가 없다.")

        data: dict[str, Any] = {"media_type": media_type}
        if text is not None:
            data["text"] = text
        if image_url:
            data["image_url"] = image_url
        if video_url:
            data["video_url"] = video_url
        if link_attachment:
            if media_type != CONTAINER_TEXT:
                raise E.ThreadsPermanentError(
                    "link_attachment 는 media_type=TEXT 에서만 사용할 수 있다."
                )
            data["link_attachment"] = link_attachment
        if reply_to_id:
            data["reply_to_id"] = reply_to_id
        if reply_control:
            data["reply_control"] = reply_control
        if alt_text:
            data["alt_text"] = alt_text
        if is_carousel_item:
            data["is_carousel_item"] = "true"
        if children:
            data["children"] = ",".join(children)

        payload = self._request(
            "POST", f"/{uid}/threads", data=data,
            action="CREATE_CONTAINER", content_id=content_id,
        )
        creation_id = str(payload.get("id", ""))
        if not creation_id:
            raise E.ThreadsPermanentError(
                f"컨테이너 생성 응답에 id 가 없다: {payload}", endpoint="/threads"
            )
        return creation_id

    def publish_container(
        self, creation_id: str, *, user_id: str | None = None, content_id: int | None = None
    ) -> str:
        """POST /{user-id}/threads_publish — 컨테이너를 실제 게시물로 발행."""
        uid = user_id or self.user_id
        if not uid:
            raise E.ThreadsPermanentError("Threads user id 가 없다.")
        payload = self._request(
            "POST", f"/{uid}/threads_publish",
            data={"creation_id": creation_id},
            action="PUBLISH", content_id=content_id,
        )
        media_id = str(payload.get("id", ""))
        if not media_id:
            raise E.ThreadsPermanentError(f"발행 응답에 id 가 없다: {payload}")
        return media_id

    def get_media(
        self, media_id: str, fields: str = DEFAULT_MEDIA_FIELDS, *, content_id: int | None = None
    ) -> dict[str, Any]:
        """GET /{media-id} — 게시물 상세 조회(permalink 확보용)."""
        return self._request(
            "GET", f"/{media_id}", params={"fields": fields},
            action="FETCH", content_id=content_id,
        )

    def list_threads(
        self,
        *,
        user_id: str | None = None,
        fields: str = DEFAULT_MEDIA_FIELDS,
        limit: int = 25,
        since: str | None = None,
        until: str | None = None,
        after: str | None = None,
    ) -> dict[str, Any]:
        """GET /{user-id}/threads — 내 게시물 목록."""
        uid = user_id or self.user_id
        params: dict[str, Any] = {"fields": fields, "limit": limit}
        if since:
            params["since"] = since
        if until:
            params["until"] = until
        if after:
            params["after"] = after
        return self._request("GET", f"/{uid}/threads", params=params, action="FETCH")

    def get_publishing_limit(self, *, user_id: str | None = None) -> dict[str, Any]:
        """GET /{user-id}/threads_publishing_limit — 24시간 쿼터 사용량."""
        uid = user_id or self.user_id
        fields = "quota_usage,config,reply_quota_usage,reply_config,delete_quota_usage,delete_config"
        return self._request(
            "GET", f"/{uid}/threads_publishing_limit",
            params={"fields": fields}, action="RATE_LIMIT_CHECK",
        )

    def delete_media(self, media_id: str, *, content_id: int | None = None) -> bool:
        """DELETE /{media-id} — 게시물 삭제.

        threads_delete 권한이 필요하고 24시간당 100회로 제한된다.
        """
        payload = self._request(
            "DELETE", f"/{media_id}", action="DELETE", content_id=content_id
        )
        return bool(payload.get("success", True))

    # ------------------------------------------------------------------ #
    # 공식 API 미지원 기능
    # ------------------------------------------------------------------ #
    def edit_media(self, *_args, **_kwargs):
        """게시물 수정: 현재 공식 API에서 지원하지 않음.

        Threads API 에는 게시물 텍스트를 수정하는 엔드포인트가 없다.
        이 프로그램은 `PublisherService.replace_post()` 로
        "삭제 후 새 글 게시"를 통해 대체한다(삭제 권한이 있을 때만).
        """
        raise E.ThreadsNotSupportedError(
            "게시물 수정은 현재 Threads 공식 API에서 지원하지 않는다. "
            "삭제 후 재게시(replace)를 사용한다."
        )

    def schedule_post(self, *_args, **_kwargs):
        """서버측 예약 게시: 현재 공식 API에서 지원하지 않음."""
        raise E.ThreadsNotSupportedError(
            "Threads API 는 서버측 예약 게시를 지원하지 않는다. "
            "이 프로그램의 스케줄러가 예약 시각에 직접 게시한다."
        )
