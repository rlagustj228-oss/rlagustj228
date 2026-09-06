"""관리자 페이지(HTML). 서버 렌더 + 바닐라 JS 로 유지보수 부담을 줄인다."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.api.deps import optional_admin
from app.config import settings
from app.models import AdminUser

BASE = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE / "templates"))
templates.env.globals["app_name"] = settings.app_name

router = APIRouter(tags=["pages"], include_in_schema=False)

PAGES = {
    "/": ("dashboard.html", "대시보드"),
    "/contents": ("contents.html", "콘텐츠 관리"),
    "/categories": ("categories.html", "카테고리 · 프롬프트"),
    "/settings": ("settings.html", "설정 · 연결"),
    "/logs": ("logs.html", "로그"),
}


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, admin: AdminUser | None = Depends(optional_admin)):
    if admin:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse(request, "login.html", {"title": "로그인"})


def _page(path: str):
    template, title = PAGES[path]

    def handler(request: Request, admin: AdminUser | None = Depends(optional_admin)):
        if admin is None:
            return RedirectResponse("/login", status_code=302)
        return templates.TemplateResponse(
            request,
            template,
            {"title": title, "username": admin.username, "active": path},
        )

    return handler


for _path in PAGES:
    router.add_api_route(_path, _page(_path), methods=["GET"], response_class=HTMLResponse)
