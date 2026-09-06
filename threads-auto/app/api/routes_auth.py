"""관리자 로그인/로그아웃."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, touch_login
from app.database import get_db
from app.logging_config import get_logger
from app.models import AdminUser
from app.schemas.common import LoginRequest, LoginResponse, Message
from app.security import (
    clear_auth_cookies,
    create_access_token,
    new_csrf_token,
    set_auth_cookies,
)
from app.utils.crypto import verify_password

logger = get_logger("api.auth")
router = APIRouter(prefix="/api/auth", tags=["auth"])

MAX_FAILED = 8
LOCK_MINUTES = 10


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginResponse:
    user = db.execute(
        select(AdminUser).where(AdminUser.username == payload.username)
    ).scalars().first()

    now = datetime.now(timezone.utc)
    if user and user.locked_until:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"로그인 시도가 너무 많다. {LOCK_MINUTES}분 뒤 다시 시도한다.",
            )

    # 사용자 존재 여부를 노출하지 않기 위해 실패 메시지를 통일한다.
    if user is None or not verify_password(payload.password, user.password_hash):
        if user is not None:
            user.failed_login_count += 1
            if user.failed_login_count >= MAX_FAILED:
                user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                user.failed_login_count = 0
            db.commit()
        client = request.client.host if request.client else "-"
        logger.warning("로그인 실패: username=%s ip=%s", payload.username, client)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="아이디 또는 비밀번호가 올바르지 않다.",
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="비활성 계정이다.")

    touch_login(db, user)
    token = create_access_token(user.username)
    csrf = new_csrf_token()
    set_auth_cookies(response, token, csrf)
    logger.info("로그인 성공: %s", user.username)
    return LoginResponse(username=user.username, csrf_token=csrf)


@router.post("/logout", response_model=Message)
def logout(response: Response) -> Message:
    clear_auth_cookies(response)
    return Message(message="로그아웃했다.")


@router.get("/me", response_model=Message)
def me(admin: AdminUser = Depends(get_current_admin)) -> Message:
    return Message(message=admin.username, detail={"username": admin.username})
