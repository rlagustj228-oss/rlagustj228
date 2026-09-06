@echo off
chcp 65001 >nul
REM ---------------------------------------------------------------------
REM  threads-auto  Windows 실행 (명령 프롬프트용)
REM  PowerShell 을 쓴다면 deploy\run_windows.ps1 을 권장한다.
REM
REM  주의: 이 창을 닫으면 프로그램도 멈춘다.
REM        24시간 자동 게시는 클라우드 서버에 배포해야 한다(README 11장).
REM ---------------------------------------------------------------------
cd /d "%~dp0.."
set PYTHONUTF8=1

if not exist .venv (
    echo [1/4] 가상환경을 만든다...
    py -3.12 -m venv .venv 2>nul || python -m venv .venv
    if errorlevel 1 (
        echo [실패] Python 3.11 이상을 찾지 못했다.
        echo        https://www.python.org/downloads/ 에서 3.12 를 설치한다.
        echo        설치 화면에서 "Add python.exe to PATH" 를 반드시 체크한다.
        pause & exit /b 1
    )
)

echo [2/4] 패키지를 설치한다...
.venv\Scripts\python.exe -m pip install --upgrade pip --quiet
.venv\Scripts\python.exe -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [실패] 패키지 설치 실패. Python 3.12 로 다시 시도한다.
    pause & exit /b 1
)

if not exist .env (
    echo [3/4] .env 를 만든다. 저장할 때 인코딩을 UTF-8 로 둔다.
    copy .env.example .env >nul
    notepad .env
) else (
    echo [3/4] .env 를 사용한다.
)

echo [4/4] 자가 점검...
.venv\Scripts\python.exe scripts\check_env.py
if errorlevel 1 (
    echo.
    echo 점검에서 문제가 발견됐다. 위 [실패] 항목을 해결한 뒤 다시 실행한다.
    pause & exit /b 1
)

echo.
echo 서버를 시작한다. 브라우저에서 http://127.0.0.1:8000 을 연다.
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
