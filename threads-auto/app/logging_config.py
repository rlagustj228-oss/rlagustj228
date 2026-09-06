"""파일 + 콘솔 로깅. 게시 성공/실패 상세는 DB(PostLog)에도 남는다."""
from __future__ import annotations

import logging
import logging.handlers
import sys

from app.config import settings

_CONFIGURED = False


def setup_logging() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return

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
