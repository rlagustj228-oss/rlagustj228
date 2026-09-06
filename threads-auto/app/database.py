"""SQLAlchemy 엔진/세션. SQLite 로 시작하고 DATABASE_URL 만 바꾸면 PostgreSQL 로 간다."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import BASE_DIR, settings


def _normalize_url(url: str) -> str:
    """상대경로 SQLite 를 절대경로로 바꿔 실행 위치와 무관하게 같은 DB 를 쓴다.

    Windows 주의: 절대경로를 그대로 붙이면 'sqlite:///C:\\proj\\data\\x.db' 처럼
    역슬래시가 들어가 URL 파싱이 흔들린다. as_posix() 로 슬래시 형태를 쓴다.
    """
    prefix = "sqlite:///"
    if url.startswith(prefix) and not url.startswith(prefix + "/"):
        rel = url[len(prefix):]
        if rel in (":memory:", ""):
            return url
        abs_path = (BASE_DIR / rel).resolve()
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        return f"{prefix}{abs_path.as_posix()}"
    return url


DATABASE_URL = _normalize_url(settings.database_url)
IS_SQLITE = DATABASE_URL.startswith("sqlite")

_connect_args = {"check_same_thread": False} if IS_SQLITE else {}

engine: Engine = create_engine(
    DATABASE_URL,
    connect_args=_connect_args,
    pool_pre_ping=True,
    future=True,
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - 드라이버 의존
    """SQLite 동시성/무결성 향상. 스케줄러와 웹이 같은 파일을 쓰므로 WAL 을 켠다."""
    if not IS_SQLITE:
        return
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=10000")
    cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Iterator[Session]:
    """FastAPI 의존성."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """스케줄러/스크립트용 트랜잭션 컨텍스트."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db() -> None:
    """테이블 생성. 운영에서 스키마가 바뀌면 Alembic 도입을 권장한다."""
    from app import models  # noqa: F401  (모든 모델을 metadata 에 등록시킨다)

    if IS_SQLITE and ":memory:" not in DATABASE_URL:
        Path(DATABASE_URL.replace("sqlite:///", "")).parent.mkdir(parents=True, exist_ok=True)
    models.Base.metadata.create_all(bind=engine)
