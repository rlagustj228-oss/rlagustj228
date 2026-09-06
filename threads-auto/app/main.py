"""FastAPI 진입점."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import bootstrap
from app.api import (
    routes_auth,
    routes_categories,
    routes_content,
    routes_pages,
    routes_system,
)
from app.config import settings
from app.logging_config import get_logger, setup_logging
from app.scheduler import shutdown_scheduler, start_scheduler
from app.security import SECURITY_HEADERS

setup_logging()
logger = get_logger("main")

BASE = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("=" * 60)
    logger.info("%s 기동. 환경=%s 타임존=%s", settings.app_name, settings.app_env, settings.timezone)
    logger.info("AI 프로바이더=%s / 임베딩=%s", settings.ai_provider, settings.embedding_provider)
    if settings.uses_paid_ai:
        logger.warning("유료 API 구성이다. 요금이 발생할 수 있다.")
    else:
        logger.info("무료 구성이다. 외부 AI 요금이 발생하지 않는다.")
    logger.info("=" * 60)

    bootstrap.run()
    start_scheduler()
    try:
        yield
    finally:
        shutdown_scheduler()
        logger.info("종료했다.")


app = FastAPI(
    title="threads-auto",
    description="Threads 계정 자동 운영 프로그램",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url=None,
)

app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")

app.include_router(routes_pages.router)
app.include_router(routes_auth.router)
app.include_router(routes_content.router)
app.include_router(routes_categories.router)
app.include_router(routes_system.router)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    # 브라우저에서 페이지를 열었는데 인증이 없으면 로그인으로 보낸다.
    if exc.status_code == 401 and "text/html" in request.headers.get("accept", ""):
        from fastapi.responses import RedirectResponse

        return RedirectResponse("/login", status_code=302)
    return JSONResponse(
        status_code=exc.status_code,
        content={"ok": False, "detail": exc.detail},
    )


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(p) for p in first.get("loc", [])[1:]) or "입력값"
    return JSONResponse(
        status_code=422,
        content={"ok": False, "detail": f"{field}: {first.get('msg', '잘못된 값이다.')}"},
    )


@app.exception_handler(Exception)
async def unhandled_handler(_request: Request, exc: Exception):
    logger.exception("처리되지 않은 오류")
    return JSONResponse(
        status_code=500,
        content={"ok": False, "detail": "서버 오류가 발생했다. 로그를 확인한다."},
    )


def run() -> None:
    """python -m app.main 으로도 실행할 수 있게 한다."""
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=not settings.is_production,
    )


if __name__ == "__main__":
    run()
