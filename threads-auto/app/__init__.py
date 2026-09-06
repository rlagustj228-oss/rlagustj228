"""threads-auto: Threads 계정 자동 운영 프로그램."""
from __future__ import annotations

import sys
import warnings

__version__ = "1.0.0"

# ---------------------------------------------------------------------------
# 파이썬 버전 확인
#   enum.StrEnum(3.11+) 등을 쓰므로 3.10 이하에서는 알 수 없는 ImportError 가 난다.
#   여기서 먼저 잡아 원인을 분명히 알려준다.
# ---------------------------------------------------------------------------
MIN_PYTHON = (3, 11)
TESTED_MAX_PYTHON = (3, 13)

if sys.version_info < MIN_PYTHON:
    _cur = ".".join(map(str, sys.version_info[:3]))
    raise RuntimeError(
        f"이 프로그램은 Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} 이상이 필요하다. "
        f"지금 실행 중인 버전은 {_cur} 다.\n"
        "  Windows: https://www.python.org/downloads/ 에서 3.12 를 설치한다.\n"
        "           설치 화면에서 'Add python.exe to PATH' 를 반드시 체크한다.\n"
        "  설치 후 새 PowerShell 을 열고 가상환경을 다시 만든다:\n"
        "           py -3.12 -m venv .venv"
    )

if sys.version_info[:2] > TESTED_MAX_PYTHON:
    warnings.warn(
        f"Python {sys.version_info[0]}.{sys.version_info[1]} 은 아직 검증되지 않았다. "
        "일부 패키지(pydantic-core, bcrypt 등)의 Windows 휠이 없어 "
        "'pip install' 이 컴파일을 시도하다 실패할 수 있다. "
        "설치가 실패하면 Python 3.12 를 사용한다.",
        RuntimeWarning,
        stacklevel=2,
    )
