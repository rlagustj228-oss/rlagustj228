"""Threads(Graph) API 오류 분류. 재시도 여부를 여기서 결정한다."""
from __future__ import annotations

# Meta Graph API 오류 코드 (Threads API 도 동일 체계를 쓴다)
AUTH_ERROR_CODES = {102, 190, 463, 467, 2500}
AUTH_SUBCODES = {458, 459, 460, 463, 464, 467, 492}
RATE_LIMIT_CODES = {4, 17, 32, 341, 613, 80001, 80002, 80003, 80004, 80005, 80006, 80007}
TRANSIENT_CODES = {1, 2, 8, 368}
# 컨테이너가 아직 처리 중일 때
MEDIA_NOT_READY_CODES = {9007, 24}


class ThreadsError(Exception):
    """모든 Threads API 오류의 부모."""

    retryable = False

    def __init__(
        self,
        message: str,
        *,
        code: str | int | None = None,
        subcode: str | int | None = None,
        http_status: int | None = None,
        body: str | None = None,
        endpoint: str = "",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = str(code) if code is not None else None
        self.subcode = str(subcode) if subcode is not None else None
        self.http_status = http_status
        self.body = body
        self.endpoint = endpoint

    def as_dict(self) -> dict:
        return {
            "type": type(self).__name__,
            "message": self.message,
            "code": self.code,
            "subcode": self.subcode,
            "http_status": self.http_status,
            "endpoint": self.endpoint,
            "retryable": self.retryable,
        }

    def __str__(self) -> str:  # pragma: no cover
        return f"[{type(self).__name__}] code={self.code} sub={self.subcode} {self.message}"


class ThreadsAuthError(ThreadsError):
    """토큰 만료/무효/권한 부족. 재시도해도 소용없고 자동 게시를 즉시 멈춰야 한다."""

    retryable = False


class ThreadsRateLimitError(ThreadsError):
    """호출 한도 초과. 시간을 두고 재시도한다."""

    retryable = True

    def __init__(self, *args, retry_after: int = 900, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.retry_after = retry_after


class ThreadsTransientError(ThreadsError):
    """일시적 오류(5xx, 네트워크, 미디어 처리 중). 재시도 대상."""

    retryable = True


class ThreadsPermanentError(ThreadsError):
    """요청 자체가 잘못됨(잘못된 파라미터 등). 재시도 금지."""

    retryable = False


class ThreadsNotSupportedError(ThreadsError):
    """공식 API 가 지원하지 않는 기능을 호출했을 때."""

    retryable = False


def classify(
    *,
    http_status: int | None,
    code: str | int | None,
    subcode: str | int | None,
    message: str,
    body: str | None = None,
    endpoint: str = "",
) -> ThreadsError:
    """HTTP 상태와 Meta 오류 코드로 적절한 예외 인스턴스를 만든다."""
    try:
        icode = int(code) if code is not None else None
    except (TypeError, ValueError):
        icode = None
    try:
        isub = int(subcode) if subcode is not None else None
    except (TypeError, ValueError):
        isub = None

    kwargs = dict(code=code, subcode=subcode, http_status=http_status, body=body, endpoint=endpoint)

    if http_status in (401, 403) or (icode in AUTH_ERROR_CODES) or (isub in AUTH_SUBCODES):
        return ThreadsAuthError(message, **kwargs)
    if http_status == 429 or (icode in RATE_LIMIT_CODES):
        return ThreadsRateLimitError(message, **kwargs)
    if icode in MEDIA_NOT_READY_CODES:
        return ThreadsTransientError(message, **kwargs)
    if (http_status is not None and http_status >= 500) or (icode in TRANSIENT_CODES):
        return ThreadsTransientError(message, **kwargs)
    return ThreadsPermanentError(message, **kwargs)
