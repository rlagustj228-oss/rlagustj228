"""실행 전 자가 점검 스크립트.

    python scripts/check_env.py

서버를 띄우기 전에 "지금 이 상태로 실행되는가"를 항목별로 확인한다.
문제가 있으면 원인과 해결 명령까지 같이 알려준다.
"""
from __future__ import annotations

import importlib.util
import os
import socket
import sys
import traceback
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
IS_WINDOWS = os.name == "nt"

# scripts/ 안에서 실행되면 sys.path[0] 이 scripts 라 app 패키지를 못 찾는다.
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

OK, WARN, FAIL = "[ OK ]", "[경고]", "[실패]"
_results: list[tuple[str, str]] = []


def report(level: str, title: str, detail: str = "") -> None:
    _results.append((level, title))
    print(f"{level} {title}")
    if detail:
        for line in detail.splitlines():
            print(f"       {line}")


def section(name: str) -> None:
    print()
    print(f"── {name} " + "─" * max(0, 56 - len(name)))


# --------------------------------------------------------------------------- #
def check_cwd_and_files() -> bool:
    section("1. 프로젝트 위치와 핵심 파일")

    main_py = PROJECT_DIR / "app" / "main.py"
    if main_py.exists():
        report(OK, f"app/main.py 존재 ({main_py})")
    else:
        report(FAIL, "app/main.py 가 없다", f"찾은 위치: {main_py}")
        return False

    cwd = Path.cwd().resolve()
    if cwd != PROJECT_DIR:
        report(
            FAIL,
            "현재 작업 폴더가 프로젝트 폴더가 아니다",
            f"지금 위치 : {cwd}\n"
            f"있어야 할 곳: {PROJECT_DIR}\n"
            "uvicorn 은 현재 폴더에서 app 패키지를 찾는다. 이대로 실행하면\n"
            "  ModuleNotFoundError: No module named 'app.main'\n"
            "이 뜬다. 아래로 이동한 뒤 다시 실행한다.\n"
            f"  cd {PROJECT_DIR}",
        )
        return False
    report(OK, f"작업 폴더가 프로젝트 루트다 ({cwd})")

    missing = [
        rel for rel in ("requirements.txt", "app/config.py", "app/database.py",
                        "app/templates/base.html", "app/static/app.js")
        if not (PROJECT_DIR / rel).exists()
    ]
    if missing:
        report(FAIL, "필수 파일이 없다", "\n".join(missing))
        return False
    report(OK, "필수 파일이 모두 있다")
    return True


def check_python() -> bool:
    section("2. 파이썬 버전")
    major, minor = sys.version_info[:2]
    print(f"       실행 파일: {sys.executable}")
    if (major, minor) < (3, 11):
        report(
            FAIL,
            f"Python {major}.{minor} 은 지원하지 않는다 (3.11 이상 필요)",
            "https://www.python.org/downloads/ 에서 3.12 를 설치한다.\n"
            "설치 시 'Add python.exe to PATH' 체크. 이후:\n"
            "  py -3.12 -m venv .venv",
        )
        return False
    if (major, minor) > (3, 13):
        report(
            WARN,
            f"Python {major}.{minor} 은 검증되지 않았다",
            "pydantic-core / bcrypt 의 Windows 휠이 없으면 pip 설치가 실패할 수 있다.\n"
            "설치가 실패하면 Python 3.12 를 사용한다.",
        )
    else:
        report(OK, f"Python {major}.{minor} (지원 범위)")

    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    if in_venv:
        report(OK, "가상환경(.venv) 안에서 실행 중이다")
    else:
        report(
            WARN,
            "가상환경이 아니다",
            "전역 파이썬에 설치하면 다른 프로젝트와 충돌할 수 있다.\n"
            "  python -m venv .venv\n"
            r"  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
            if IS_WINDOWS
            else "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt",
        )
    return True


REQUIRED_MODULES = {
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "sqlalchemy": "SQLAlchemy",
    "apscheduler": "APScheduler",
    "pydantic": "pydantic",
    "pydantic_settings": "pydantic-settings",
    "jinja2": "jinja2",
    "httpx": "httpx",
    "jwt": "PyJWT",
    "bcrypt": "bcrypt",
    "cryptography": "cryptography",
    "dotenv": "python-dotenv",
    "multipart": "python-multipart",
}


def check_dependencies() -> bool:
    section("3. 의존성 설치 상태")
    missing = [
        pkg for mod, pkg in REQUIRED_MODULES.items()
        if importlib.util.find_spec(mod) is None
    ]
    if missing:
        install = (
            r".\.venv\Scripts\python.exe -m pip install -r requirements.txt"
            if IS_WINDOWS
            else ".venv/bin/pip install -r requirements.txt"
        )
        report(FAIL, f"설치되지 않은 패키지 {len(missing)}개", ", ".join(missing) + f"\n  {install}")
        return False
    report(OK, f"필수 패키지 {len(REQUIRED_MODULES)}개 모두 설치됨")

    # 타임존 데이터 (Windows 는 OS 에 tz DB 가 없어 tzdata 패키지가 반드시 필요하다)
    try:
        from zoneinfo import ZoneInfo

        ZoneInfo("Asia/Seoul")
        report(OK, "타임존 데이터(Asia/Seoul) 사용 가능")
    except Exception as exc:
        report(
            FAIL,
            "타임존 데이터를 찾을 수 없다",
            f"{exc}\n스케줄러가 동작하지 않는다. 아래로 설치한다.\n  pip install tzdata",
        )
        return False
    return True


def check_env_file() -> bool:
    section("4. .env 설정")
    env_path = PROJECT_DIR / ".env"

    if not env_path.exists():
        report(
            WARN,
            ".env 가 없다 (기본값으로 실행된다)",
            "실행은 되지만 SECRET_KEY / ADMIN_PASSWORD 가 예시값이라 위험하다.\n"
            "  copy .env.example .env" if IS_WINDOWS else "  cp .env.example .env",
        )
    else:
        try:
            env_path.read_text(encoding="utf-8")
            report(OK, ".env 를 UTF-8 로 읽을 수 있다")
        except UnicodeDecodeError:
            report(
                FAIL,
                ".env 가 UTF-8 이 아니다",
                "메모장에서 'ANSI' 로 저장하면 이렇게 된다.\n"
                "메모장 → 다른 이름으로 저장 → 인코딩을 'UTF-8' 로 바꿔 저장한다.\n"
                "PowerShell 로 고치려면:\n"
                "  Get-Content .env | Set-Content -Encoding utf8 .env.fixed\n"
                "  Move-Item -Force .env.fixed .env",
            )
            return False

    try:
        from app.config import settings
    except Exception as exc:  # ConfigError 포함
        report(FAIL, "설정을 읽지 못했다", str(exc))
        return False

    print(f"       DB          : {settings.database_url}")
    print(f"       AI 프로바이더: {settings.ai_provider}")
    print(f"       임베딩      : {settings.embedding_provider}")
    print(f"       타임존      : {settings.timezone}")
    print(f"       스케줄러    : {'켜짐' if settings.scheduler_enabled else '꺼짐'}")

    insecure = {
        "change-this-password",
        "change-me-please-generate-a-random-48-byte-key",
        "dev-only-insecure-secret-key-change-me",
    }
    if settings.secret_key in insecure:
        report(
            WARN,
            "SECRET_KEY 가 예시값 그대로다",
            "아래로 만들어 .env 에 넣는다.\n"
            '  python -c "import secrets;print(secrets.token_urlsafe(48))"',
        )
    else:
        report(OK, "SECRET_KEY 가 설정돼 있다")

    if settings.admin_password in insecure:
        report(WARN, "ADMIN_PASSWORD 가 예시값 그대로다", ".env 에서 바꾼다.")
    else:
        report(OK, "ADMIN_PASSWORD 가 설정돼 있다")

    if settings.uses_paid_ai:
        report(
            WARN,
            "유료 AI 구성이다 (요금 발생 가능)",
            "무료로 쓰려면 .env 에서 AI_PROVIDER=template 또는 gemini 로 바꾼다.",
        )
    else:
        report(OK, "무료 구성이다 (외부 AI 요금 없음)")

    if not settings.scheduler_enabled:
        report(WARN, "SCHEDULER_ENABLED=false — 자동 게시가 돌지 않는다")
    return True


def check_import_app() -> bool:
    section("5. app.main:app import")
    try:
        from app.main import app

        report(OK, f"import 성공 — {app.title} v{app.version}")
        routes = [r for r in app.routes if getattr(r, "methods", None)]
        report(OK, f"등록된 라우트 {len(routes)}개")
        return True
    except Exception:
        report(FAIL, "app.main:app 을 불러오지 못했다", traceback.format_exc())
        return False


def check_database() -> bool:
    section("6. 데이터베이스 초기화")
    try:
        from sqlalchemy import inspect

        from app.database import DATABASE_URL, engine, init_db

        init_db()
        tables = sorted(inspect(engine).get_table_names())
        report(OK, f"DB 초기화 성공 — 테이블 {len(tables)}개")
        print("       " + ", ".join(tables))

        if DATABASE_URL.startswith("sqlite:///"):
            db_file = Path(DATABASE_URL.replace("sqlite:///", ""))
            if db_file.exists():
                report(OK, f"DB 파일 생성됨 ({db_file}, {db_file.stat().st_size:,} bytes)")
            else:
                report(WARN, "DB 파일이 아직 없다(첫 쓰기 때 생성된다)")
        return True
    except Exception:
        report(FAIL, "DB 초기화 실패", traceback.format_exc())
        return False


def check_bootstrap() -> bool:
    section("7. 초기 데이터 심기")
    try:
        from sqlalchemy import func, select

        from app import bootstrap
        from app.database import session_scope
        from app.models import AdminUser, BannedWord, Category, PromptTemplate

        bootstrap.run()
        with session_scope() as db:
            admins = db.execute(select(func.count(AdminUser.id))).scalar_one()
            cats = db.execute(select(func.count(Category.id))).scalar_one()
            words = db.execute(select(func.count(BannedWord.id))).scalar_one()
            prompts = db.execute(select(func.count(PromptTemplate.id))).scalar_one()

        if admins == 0:
            report(FAIL, "관리자 계정이 생성되지 않았다", ".env 의 ADMIN_USERNAME/ADMIN_PASSWORD 확인")
            return False
        report(OK, f"관리자 {admins}명 / 카테고리 {cats}개 / 금칙어 {words}개 / 프롬프트 {prompts}개")
        return True
    except Exception:
        report(FAIL, "초기 데이터 생성 실패", traceback.format_exc())
        return False


def check_port(port: int = 8000) -> bool:
    section(f"8. 포트 {port} 사용 가능 여부")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", port))
        report(OK, f"포트 {port} 사용 가능")
        return True
    except OSError:
        kill = (
            f"  netstat -ano | findstr :{port}\n  taskkill /PID <숫자> /F"
            if IS_WINDOWS
            else f"  lsof -i :{port}\n  kill <PID>"
        )
        report(
            WARN,
            f"포트 {port} 이 이미 사용 중이다",
            "다른 포트를 쓰거나 기존 프로세스를 끈다.\n"
            f"  --port 8001 로 실행하거나\n{kill}",
        )
        return True   # 치명적이지는 않다
    finally:
        sock.close()


def check_http() -> bool:
    """TestClient 로 실제 요청을 넣어 페이지가 뜨는지 본다(서버 기동 없이)."""
    section("9. 페이지 응답 (TestClient)")
    try:
        from fastapi.testclient import TestClient

        from app.main import app
    except Exception:
        report(WARN, "TestClient 를 쓸 수 없어 건너뛴다")
        return True

    try:
        with TestClient(app) as client:
            health = client.get("/healthz")
            if health.status_code != 200:
                report(FAIL, f"/healthz 응답 {health.status_code}")
                return False
            data = health.json()
            report(OK, f"/healthz 200 — db={data.get('db')} scheduler={data.get('scheduler')}")

            login = client.get("/login")
            if login.status_code == 200 and "threads-auto" in login.text:
                report(OK, "/login 페이지 정상 렌더링")
            else:
                report(FAIL, f"/login 응답 {login.status_code}")
                return False

            root = client.get("/", follow_redirects=False)
            if root.status_code in (302, 307) and "/login" in root.headers.get("location", ""):
                report(OK, "/ 접속 시 로그인으로 이동 (정상)")
            else:
                report(WARN, f"/ 응답이 예상과 다르다 ({root.status_code})")

            from app.config import settings

            res = client.post(
                "/api/auth/login",
                json={"username": settings.admin_username, "password": settings.admin_password},
            )
            if res.status_code == 200:
                report(OK, f"관리자 로그인 성공 (아이디: {settings.admin_username})")
            else:
                report(
                    FAIL,
                    f"관리자 로그인 실패 ({res.status_code})",
                    f"{res.text}\n.env 의 ADMIN_USERNAME/ADMIN_PASSWORD 와 DB 계정이 다를 수 있다.\n"
                    "DB 를 지우고 다시 만들려면 data/threads_auto.db 를 삭제한다.",
                )
                return False
        return True
    except Exception:
        report(FAIL, "요청 처리 중 오류", traceback.format_exc())
        return False


def main() -> int:
    print("=" * 64)
    print(" threads-auto 실행 전 자가 점검")
    print("=" * 64)

    if not check_cwd_and_files():
        print("\n먼저 위 문제를 해결한 뒤 다시 실행한다.")
        return 1

    steps = (
        check_python,
        check_dependencies,
        check_env_file,
        check_import_app,
        check_database,
        check_bootstrap,
        check_port,
        check_http,
    )
    for step in steps:
        if not step():
            break

    fails = sum(1 for level, _ in _results if level == FAIL)
    warns = sum(1 for level, _ in _results if level == WARN)

    print()
    print("=" * 64)
    if fails:
        print(f" 결과: 실패 {fails}건, 경고 {warns}건 — 위 [실패] 항목을 해결한다.")
        print("=" * 64)
        return 1

    run_cmd = (
        r".\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
        if IS_WINDOWS
        else ".venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
    )
    print(f" 결과: 실행 가능하다. (경고 {warns}건)")
    print()
    print(" 실행 명령:")
    print(f"   {run_cmd}")
    print()
    print(" 접속: http://127.0.0.1:8000")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
