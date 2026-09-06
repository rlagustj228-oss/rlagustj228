@echo off
REM Windows 개발용 실행 스크립트. 이 창을 닫으면 프로그램도 멈춘다.
REM 24시간 자동 게시는 클라우드 서버에 배포해야 한다(README 참고).
cd /d "%~dp0.."
if not exist .venv (
    echo [1/3] 가상환경을 만든다...
    python -m venv .venv
)
echo [2/3] 패키지를 설치한다...
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
if not exist .env (
    echo [!] .env 가 없다. .env.example 을 복사해서 값을 채운다.
    copy .env.example .env
    notepad .env
)
echo [3/3] 서버를 시작한다. 브라우저에서 http://localhost:8000 을 연다.
uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
