"""FastAPI 공통 의존성."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminUser
from app.security import decode_access_token, get_token_from_request, verify_csrf


def get_current_admin(
    request: Request, db: Session = Depends(get_db)
) -> AdminUser:
    token = get_token_from_request(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="로그인이 필요하다."
        )
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="세션이 만료됐다. 다시 로그인한다."
        )
    user = db.execute(
        select(AdminUser).where(AdminUser.username == payload.get("sub"))
    ).scalars().first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="사용할 수 없는 계정이다."
        )
    return user


def require_admin_csrf(
    request: Request, admin: AdminUser = Depends(get_current_admin)
) -> AdminUser:
    """상태를 바꾸는 요청에는 CSRF 토큰까지 확인한다."""
    verify_csrf(request)
    return admin


def optional_admin(request: Request, db: Session = Depends(get_db)) -> AdminUser | None:
    try:
        return get_current_admin(request, db)
    except HTTPException:
        return None


def touch_login(db: Session, user: AdminUser) -> None:
    user.last_login_at = datetime.now(timezone.utc)
    user.failed_login_count = 0
    user.locked_until = None
    db.commit()
