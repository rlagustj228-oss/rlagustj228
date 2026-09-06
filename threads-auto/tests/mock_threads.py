"""Threads API 목(mock).

실제 Threads API 를 테스트할 수 없으므로 httpx.MockTransport 로
공식 엔드포인트와 같은 모양의 응답을 돌려주는 가짜 서버를 만든다.
오류 시나리오(인증 실패, 레이트리밋, 5xx, 미디어 미처리)도 재현한다.
"""
from __future__ import annotations

import json
import re

import httpx


def _error(status: int, code: int, message: str, subcode: int | None = None) -> httpx.Response:
    body = {"error": {"message": message, "type": "OAuthException", "code": code}}
    if subcode is not None:
        body["error"]["error_subcode"] = subcode
    return httpx.Response(status, json=body)


class MockThreadsAPI:
    """호출을 기록하고, 지정한 시나리오대로 응답한다."""

    def __init__(
        self,
        *,
        user_id: str = "9999",
        username: str = "tester",
        fail_publish_times: int = 0,
        fail_status: int = 500,
        fail_code: int = 2,
        auth_error: bool = False,
        rate_limited: bool = False,
        quota_usage: int = 3,
        quota_total: int = 250,
    ) -> None:
        self.user_id = user_id
        self.username = username
        self.fail_publish_times = fail_publish_times
        self.fail_status = fail_status
        self.fail_code = fail_code
        self.auth_error = auth_error
        self.rate_limited = rate_limited
        self.quota_usage = quota_usage
        self.quota_total = quota_total

        self.calls: list[tuple[str, str, dict]] = []
        self.published: list[dict] = []
        self.deleted: list[str] = []
        self._container_seq = 1000
        self._media_seq = 5000

    # ------------------------------------------------------------------ #
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=self.transport(), base_url="https://graph.threads.net")

    def _record(self, request: httpx.Request) -> dict:
        params = dict(request.url.params)
        data: dict = {}
        if request.content:
            raw = request.content.decode()
            if raw.startswith("{"):
                data = json.loads(raw)
            else:
                data = dict(httpx.QueryParams(raw))
        merged = {**params, **data}
        self.calls.append((request.method, request.url.path, merged))
        return merged

    # ------------------------------------------------------------------ #
    def handle(self, request: httpx.Request) -> httpx.Response:
        payload = self._record(request)
        path = request.url.path
        method = request.method

        if self.auth_error:
            return _error(401, 190, "Invalid OAuth access token.", subcode=463)
        if self.rate_limited:
            return _error(429, 4, "Application request limit reached")

        # GET /v1.0/me
        if method == "GET" and path.endswith("/me"):
            return httpx.Response(200, json={
                "id": self.user_id,
                "username": self.username,
                "threads_profile_picture_url": "https://example.com/p.jpg",
                "threads_biography": "테스트 계정",
            })

        # POST /v1.0/{user-id}/threads  (컨테이너 생성)
        if method == "POST" and re.search(r"/\d+/threads$", path):
            text = payload.get("text", "")
            if len(text) > 500:
                return _error(400, 100, "Text is too long")
            self._container_seq += 1
            return httpx.Response(200, json={"id": str(self._container_seq)})

        # POST /v1.0/{user-id}/threads_publish
        if method == "POST" and path.endswith("/threads_publish"):
            if self.fail_publish_times > 0:
                self.fail_publish_times -= 1
                return _error(self.fail_status, self.fail_code, "Temporary server error")
            self._media_seq += 1
            media_id = str(self._media_seq)
            self.published.append({
                "id": media_id, "creation_id": payload.get("creation_id"),
            })
            self.quota_usage += 1
            return httpx.Response(200, json={"id": media_id})

        # GET /v1.0/{user-id}/threads_publishing_limit
        if method == "GET" and path.endswith("/threads_publishing_limit"):
            return httpx.Response(200, json={"data": [{
                "quota_usage": self.quota_usage,
                "config": {"quota_total": self.quota_total, "quota_duration": 86400},
                "reply_quota_usage": 0,
                "reply_config": {"quota_total": 1000, "quota_duration": 86400},
                "delete_quota_usage": len(self.deleted),
                "delete_config": {"quota_total": 100, "quota_duration": 86400},
            }]})

        # GET /v1.0/{user-id}/threads  (목록)
        if method == "GET" and re.search(r"/\d+/threads$", path):
            return httpx.Response(200, json={"data": self.published, "paging": {}})

        # DELETE /v1.0/{media-id}
        if method == "DELETE" and re.search(r"/\d+$", path):
            media_id = path.rsplit("/", 1)[-1]
            self.deleted.append(media_id)
            return httpx.Response(200, json={"success": True})

        # GET /v1.0/{media-id}  (단일 조회)
        if method == "GET" and re.search(r"/\d+$", path):
            media_id = path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={
                "id": media_id,
                "permalink": f"https://www.threads.net/@{self.username}/post/{media_id}",
                "timestamp": "2026-01-01T00:00:00+0000",
                "text": "mock",
            })

        return _error(404, 803, f"Unknown endpoint {method} {path}")
