"""최초 구동 시 필요한 데이터 심기."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.prompts import (
    DEFAULT_BANNED_WORDS,
    DEFAULT_CATEGORIES,
    DEFAULT_SYSTEM_PROMPT,
    DEFAULT_USER_PROMPT,
)
from app.config import settings
from app.database import init_db, session_scope
from app.logging_config import get_logger
from app.models import AdminUser, BannedWord, Category, PromptTemplate
from app.services.settings_service import ensure_defaults
from app.threads import token_manager
from app.utils.crypto import hash_password

logger = get_logger("bootstrap")

INSECURE_DEFAULTS = {
    "change-this-password",
    "change-me-please-generate-a-random-48-byte-key",
    "dev-only-insecure-secret-key-change-me",
}


def ensure_admin(db: Session) -> None:
    exists = db.execute(select(AdminUser).limit(1)).scalars().first()
    if exists:
        return
    if not settings.admin_username or not settings.admin_password:
        logger.error("ADMIN_USERNAME / ADMIN_PASSWORD 가 없어 관리자 계정을 만들지 못했다.")
        return
    db.add(
        AdminUser(
            username=settings.admin_username,
            password_hash=hash_password(settings.admin_password),
            is_active=True,
        )
    )
    db.commit()
    logger.info("관리자 계정을 생성했다: %s", settings.admin_username)


def ensure_categories(db: Session) -> None:
    if db.execute(select(Category).limit(1)).scalars().first():
        return
    for spec in DEFAULT_CATEGORIES:
        db.add(Category(**spec))
    db.commit()
    logger.info("기본 카테고리 %d개를 심었다.", len(DEFAULT_CATEGORIES))


def ensure_banned_words(db: Session) -> None:
    existing = {
        r.word for r in db.execute(select(BannedWord)).scalars().all()
    }
    added = 0
    for word in DEFAULT_BANNED_WORDS:
        if word in existing:
            continue
        db.add(BannedWord(word=word, severity="block", note="기본 금칙어"))
        added += 1
    if added:
        db.commit()
        logger.info("기본 금칙어 %d개를 심었다.", added)


def ensure_prompt(db: Session) -> None:
    tpl = db.execute(
        select(PromptTemplate).where(PromptTemplate.name == "default")
    ).scalars().first()
    if tpl:
        return
    db.add(
        PromptTemplate(
            name="default",
            system_prompt=DEFAULT_SYSTEM_PROMPT,
            user_prompt=DEFAULT_USER_PROMPT,
            description="기본 콘텐츠 생성 프롬프트. 관리자 페이지에서 수정할 수 있다.",
        )
    )
    db.commit()
    logger.info("기본 프롬프트를 심었다.")


def warn_insecure_config() -> None:
    problems = []
    if settings.secret_key in INSECURE_DEFAULTS:
        problems.append("SECRET_KEY 가 예시값 그대로다.")
    if settings.admin_password in INSECURE_DEFAULTS:
        problems.append("ADMIN_PASSWORD 가 예시값 그대로다.")
    if settings.is_production and settings.public_base_url.startswith("http://"):
        problems.append("운영 환경인데 PUBLIC_BASE_URL 이 http 다. HTTPS 를 쓴다.")
    for p in problems:
        logger.warning("[보안 경고] %s", p)
    if problems and settings.is_production:
        logger.critical("운영 환경에서 위 항목은 반드시 고쳐야 한다.")


def run() -> None:
    init_db()
    with session_scope() as db:
        ensure_defaults(db)
        ensure_admin(db)
        ensure_categories(db)
        ensure_banned_words(db)
        ensure_prompt(db)
        token_manager.bootstrap_from_env(db)
    warn_insecure_config()
    logger.info("초기화 완료.")
