"""계정/토큰 저장소. 암호화 저장 + 만료 전 자동 갱신."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.logging_config import get_logger
from app.models import EventLevel, ThreadsAccount
from app.threads import errors as E
from app.threads import oauth
from app.threads.client import ThreadsClient
from app.utils.crypto import decrypt, encrypt

logger = get_logger("threads.token")

# 만료 N일 전부터 갱신을 시도한다(장기 토큰 60일 → 50일째부터).
REFRESH_BEFORE_DAYS = 10


def get_account(db: Session) -> ThreadsAccount | None:
    """활성 계정 1개. 없으면 .env 의 수동 토큰으로 부트스트랩한다."""
    acc = db.execute(
        select(ThreadsAccount).where(ThreadsAccount.is_active.is_(True)).order_by(ThreadsAccount.id)
    ).scalars().first()
    if acc:
        return acc
    return bootstrap_from_env(db)


def bootstrap_from_env(db: Session) -> ThreadsAccount | None:
    """OAuth 를 붙이기 전에 .env 토큰만으로 바로 쓸 수 있게 해준다."""
    if not (settings.threads_access_token and settings.threads_user_id):
        return None
    acc = db.execute(
        select(ThreadsAccount).where(ThreadsAccount.threads_user_id == settings.threads_user_id)
    ).scalars().first()
    if acc:
        return acc
    acc = ThreadsAccount(
        threads_user_id=settings.threads_user_id,
        username="(env)",
        access_token_enc=encrypt(settings.threads_access_token),
        scopes=",".join(settings.scope_list),
        # .env 토큰은 만료 시각을 알 수 없다. 보수적으로 60일로 잡는다.
        token_expires_at=datetime.now(timezone.utc) + timedelta(days=60),
        is_active=True,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    logger.info(".env 의 THREADS_ACCESS_TOKEN 으로 계정을 등록했다: %s", acc.threads_user_id)
    return acc


def get_access_token(db: Session) -> str:
    acc = get_account(db)
    if not acc:
        raise E.ThreadsAuthError(
            "연결된 Threads 계정이 없다. 관리자 페이지에서 'Threads 연결'을 먼저 진행한다."
        )
    if acc.auth_failed:
        raise E.ThreadsAuthError(f"계정 인증이 실패 상태다: {acc.auth_failed_reason}")
    return decrypt(acc.access_token_enc)


def build_client(db: Session, *, on_call=None) -> ThreadsClient:
    acc = get_account(db)
    if not acc:
        raise E.ThreadsAuthError(
            "연결된 Threads 계정이 없다. 관리자 페이지에서 'Threads 연결'을 먼저 진행한다."
        )
    if acc.auth_failed:
        raise E.ThreadsAuthError(f"계정 인증이 실패 상태다: {acc.auth_failed_reason}")
    return ThreadsClient(
        access_token=decrypt(acc.access_token_enc),
        user_id=acc.threads_user_id,
        on_call=on_call,
    )


def save_long_lived_token(
    db: Session, bundle: oauth.TokenBundle, *, profile: dict | None = None
) -> ThreadsAccount:
    profile = profile or {}
    user_id = str(profile.get("id") or bundle.user_id or settings.threads_user_id or "")
    if not user_id:
        raise E.ThreadsAuthError("Threads user id 를 확인하지 못했다.")

    acc = db.execute(
        select(ThreadsAccount).where(ThreadsAccount.threads_user_id == user_id)
    ).scalars().first()
    if acc is None:
        acc = ThreadsAccount(threads_user_id=user_id, access_token_enc="")
        db.add(acc)

    acc.access_token_enc = encrypt(bundle.access_token)
    acc.token_expires_at = bundle.expires_at
    acc.last_refreshed_at = datetime.now(timezone.utc)
    acc.scopes = ",".join(settings.scope_list)
    acc.is_active = True
    acc.auth_failed = False
    acc.auth_failed_reason = ""
    if profile.get("username"):
        acc.username = str(profile["username"])
    if profile.get("threads_profile_picture_url"):
        acc.profile_picture_url = str(profile["threads_profile_picture_url"])
    db.commit()
    db.refresh(acc)
    logger.info("Threads 토큰 저장 완료: user_id=%s username=%s", acc.threads_user_id, acc.username)
    return acc


def mark_auth_failed(db: Session, reason: str) -> None:
    """인증 실패 감지 시 자동 게시를 멈추기 위한 플래그."""
    from app.services.settings_service import record_event, set_setting

    acc = db.execute(select(ThreadsAccount).where(ThreadsAccount.is_active.is_(True))).scalars().first()
    if acc:
        acc.auth_failed = True
        acc.auth_failed_reason = reason[:500]
    set_setting(db, "autopost_enabled", False)
    record_event(
        db,
        level=EventLevel.CRITICAL,
        event="AUTH_FAILED",
        message="Threads 인증 실패로 자동 게시를 중단했다.",
        detail={"reason": reason[:500]},
    )
    db.commit()
    logger.critical("Threads 인증 실패 → 자동 게시 중단: %s", reason)


def needs_refresh(acc: ThreadsAccount) -> bool:
    if not acc.token_expires_at:
        return False
    expires = acc.token_expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) >= expires - timedelta(days=REFRESH_BEFORE_DAYS)


def refresh_if_needed(db: Session, *, force: bool = False) -> bool:
    """만료 임박 토큰을 갱신한다. 갱신했으면 True."""
    acc = get_account(db)
    if not acc or acc.auth_failed:
        return False
    if not force and not needs_refresh(acc):
        return False
    try:
        bundle = oauth.refresh_long_lived(decrypt(acc.access_token_enc))
    except E.ThreadsAuthError as exc:
        mark_auth_failed(db, f"토큰 갱신 실패: {exc.message}")
        return False
    except E.ThreadsError as exc:
        logger.warning("토큰 갱신 일시 실패(다음 주기에 재시도): %s", exc)
        return False

    if not bundle.access_token:
        logger.warning("토큰 갱신 응답에 access_token 이 없다.")
        return False

    acc.access_token_enc = encrypt(bundle.access_token)
    acc.token_expires_at = bundle.expires_at
    acc.last_refreshed_at = datetime.now(timezone.utc)
    db.commit()
    logger.info("Threads 장기 토큰 갱신 완료. 만료 예정: %s", acc.token_expires_at)
    return True
