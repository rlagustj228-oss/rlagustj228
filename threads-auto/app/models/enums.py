"""상태값 상수. DB 에는 문자열로 저장해 마이그레이션 부담을 줄인다."""
from __future__ import annotations

from enum import StrEnum


class ContentStatus(StrEnum):
    DRAFT = "DRAFT"            # 생성 직후, 검사 전
    QUEUED = "QUEUED"          # 모든 검사 통과, 예약 대기
    SCHEDULED = "SCHEDULED"    # 게시 시각이 잡힘
    POSTING = "POSTING"        # 게시 진행 중(중복 실행 방지용 잠금)
    POSTED = "POSTED"          # 게시 성공
    FAILED = "FAILED"          # 재시도 소진 후 실패
    CANCELLED = "CANCELLED"    # 사용자가 취소
    REJECTED = "REJECTED"      # 파이프라인 검사에서 폐기(중복/금칙어/품질미달)
    NEEDS_REVIEW = "NEEDS_REVIEW"  # 출처 확인 필요 → 사람이 승인해야 게시


ACTIVE_QUEUE_STATUSES = (ContentStatus.QUEUED, ContentStatus.SCHEDULED)
TERMINAL_STATUSES = (ContentStatus.POSTED, ContentStatus.CANCELLED, ContentStatus.REJECTED)


class MediaType(StrEnum):
    TEXT = "TEXT"
    IMAGE = "IMAGE"
    LINK = "LINK"   # 내부 구분값. Threads API 에는 TEXT + link_attachment 로 전송한다.


class PostAction(StrEnum):
    CREATE_CONTAINER = "CREATE_CONTAINER"
    PUBLISH = "PUBLISH"
    FETCH = "FETCH"
    DELETE = "DELETE"
    RATE_LIMIT_CHECK = "RATE_LIMIT_CHECK"
    TOKEN_REFRESH = "TOKEN_REFRESH"


class EventLevel(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"
