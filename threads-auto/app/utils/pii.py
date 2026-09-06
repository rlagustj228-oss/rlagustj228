"""민감한 개인정보 자동 제거. 자동 게시 전에 반드시 통과시킨다."""
from __future__ import annotations

import re

PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    # 주민등록번호
    ("rrn", re.compile(r"\b\d{6}\s*[-–]\s*[1-4]\d{6}\b"), "[개인정보 삭제]"),
    # 카드번호(4-4-4-4)
    ("card", re.compile(r"\b(?:\d{4}[ -]){3}\d{4}\b"), "[개인정보 삭제]"),
    # 휴대폰
    ("phone", re.compile(r"\b01[016789][-. ]?\d{3,4}[-. ]?\d{4}\b"), "[연락처 삭제]"),
    # 일반 전화
    ("tel", re.compile(r"\b0(?:2|[3-6][1-5])[-. ]?\d{3,4}[-. ]?\d{4}\b"), "[연락처 삭제]"),
    # 이메일
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[이메일 삭제]"),
    # 계좌번호로 보이는 긴 숫자열
    ("account", re.compile(r"\b\d{2,3}-\d{2,6}-\d{4,8}\b"), "[계좌정보 삭제]"),
]


def scrub(text: str) -> tuple[str, list[str]]:
    """개인정보를 마스킹한 텍스트와, 어떤 종류가 걸렸는지 목록을 돌려준다."""
    found: list[str] = []
    out = text or ""
    for name, pattern, replacement in PATTERNS:
        if pattern.search(out):
            found.append(name)
            out = pattern.sub(replacement, out)
    return out, found


def contains_pii(text: str) -> bool:
    return bool(scrub(text)[1])
