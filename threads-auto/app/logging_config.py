"""파일 + 콘솔 로깅. 게시 성공/실패 상세는 DB(PostLog)에도 남는다."""
from __future__ import annotations

import logging
import logging.handlers
import sys

from app.config import settings

_CONFIGURED = False


def _force_utf8_console() -> None:
    """Windows 콘솔이 cp949 라 한글 로그에서 UnicodeEncodeError 가 나는 것을 막는다.

    출력이 파일/파이프로 리다이렉트되면 파이썬이 로캘 인코딩(cp949)을 쓰는데,
    이모지나 일부 기호가 섞이면 로깅이 예외를 던지고 요청까지 실패한다.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="backslashreplace")
        except (ValueError, OSError):
            # 이미 닫혔거나 재설정할 수 없는 스트림이면 그냥 넘어간다.
            pass


def setup_logging() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return

    _force_utf8_console()

    log_dir = settings.log_path
    log_dir.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)-28s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root = logging.getLogger()
    root.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))
    root.handlers.clear()

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)

    app_file = logging.handlers.RotatingFileHandler(
        log_dir / "app.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    app_file.setFormatter(fmt)
    root.addHandler(app_file)

    err_file = logging.handlers.RotatingFileHandler(
        log_dir / "error.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    err_file.setLevel(logging.WARNING)
    err_file.setFormatter(fmt)
    root.addHandler(err_file)

    # 게시 전용 로그(운영 중 확인이 가장 잦다)
    post_logger = logging.getLogger("threads.publish")
    post_file = logging.handlers.RotatingFileHandler(
        log_dir / "publish.log", maxBytes=10 * 1024 * 1024, backupCount=10, encoding="utf-8"
    )
    post_file.setFormatter(fmt)
    post_logger.addHandler(post_file)

    for noisy in ("httpx", "httpcore", "apscheduler.executors.default"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
