# =====================================================================
#  threads-auto  Windows 실행 스크립트 (PowerShell)
#
#  사용법: 프로젝트 폴더(threads-auto)에서
#      powershell -ExecutionPolicy Bypass -File .\deploy\run_windows.ps1
#
#  ExecutionPolicy 오류가 나면 위처럼 -ExecutionPolicy Bypass 를 붙이면 된다.
#  이 스크립트는 가상환경 활성화 없이 .venv 의 python.exe 를 직접 부르므로
#  Activate.ps1 차단 문제를 아예 겪지 않는다.
# =====================================================================
$ErrorActionPreference = "Stop"

# 프로젝트 루트로 이동 (이 파일은 deploy/ 안에 있다)
$ProjectDir = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectDir
Write-Host "프로젝트 폴더: $ProjectDir" -ForegroundColor Cyan

# 한글 출력 깨짐 방지
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# ---------------------------------------------------------------------
# 1) 파이썬 확인
# ---------------------------------------------------------------------
$PythonExe = $null
foreach ($candidate in @("py -3.12", "py -3.11", "python")) {
    $parts = $candidate.Split(" ")
    $cmd = Get-Command $parts[0] -ErrorAction SilentlyContinue
    if ($cmd) {
        try {
            $ver = & $parts[0] $parts[1..($parts.Length - 1)] -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($ver -and [version]$ver -ge [version]"3.11") {
                $PythonExe = $candidate
                Write-Host "[1/5] Python $ver 을 사용한다 ($candidate)" -ForegroundColor Green
                break
            }
        } catch { }
    }
}
if (-not $PythonExe) {
    Write-Host "[실패] Python 3.11 이상을 찾지 못했다." -ForegroundColor Red
    Write-Host "       https://www.python.org/downloads/ 에서 3.12 를 설치한다."
    Write-Host "       설치 화면에서 'Add python.exe to PATH' 를 반드시 체크한다."
    exit 1
}

# ---------------------------------------------------------------------
# 2) 가상환경
# ---------------------------------------------------------------------
$VenvPython = Join-Path $ProjectDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[2/5] 가상환경을 만든다..." -ForegroundColor Green
    $parts = $PythonExe.Split(" ")
    & $parts[0] $parts[1..($parts.Length - 1)] -m venv .venv
} else {
    Write-Host "[2/5] 가상환경이 이미 있다." -ForegroundColor Green
}

# ---------------------------------------------------------------------
# 3) 패키지 설치
# ---------------------------------------------------------------------
Write-Host "[3/5] 패키지를 설치한다..." -ForegroundColor Green
& $VenvPython -m pip install --upgrade pip --quiet
& $VenvPython -m pip install -r requirements.txt --quiet
if ($LASTEXITCODE -ne 0) {
    Write-Host "[실패] 패키지 설치에 실패했다." -ForegroundColor Red
    Write-Host "       Python 3.14 등 최신 버전이면 일부 패키지 휠이 없을 수 있다."
    Write-Host "       Python 3.12 로 다시 시도한다:  py -3.12 -m venv .venv"
    exit 1
}

# ---------------------------------------------------------------------
# 4) .env
# ---------------------------------------------------------------------
if (-not (Test-Path ".env")) {
    Write-Host "[4/5] .env 가 없어서 새로 만든다." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"

    # SECRET_KEY 를 자동 생성해 넣는다
    $secret = & $VenvPython -c "import secrets;print(secrets.token_urlsafe(48))"
    $content = Get-Content ".env" -Encoding UTF8
    $content = $content -replace '^SECRET_KEY=.*$', "SECRET_KEY=$secret"
    # UTF-8(BOM 없이)로 저장한다. 메모장 ANSI 저장 문제를 피한다.
    [System.IO.File]::WriteAllLines(
        (Join-Path $ProjectDir ".env"), $content, (New-Object System.Text.UTF8Encoding($false))
    )
    Write-Host "       SECRET_KEY 를 자동 생성했다." -ForegroundColor Green
    Write-Host "       ADMIN_PASSWORD 는 직접 바꾸는 것을 권장한다: notepad .env" -ForegroundColor Yellow
} else {
    Write-Host "[4/5] .env 를 사용한다." -ForegroundColor Green
}

# ---------------------------------------------------------------------
# 5) 자가 점검 후 실행
# ---------------------------------------------------------------------
Write-Host "[5/5] 자가 점검을 실행한다..." -ForegroundColor Green
& $VenvPython scripts\check_env.py
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "점검에서 문제가 발견됐다. 위 [실패] 항목을 해결한 뒤 다시 실행한다." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "서버를 시작한다. 브라우저에서 http://127.0.0.1:8000 을 연다." -ForegroundColor Cyan
Write-Host "종료하려면 Ctrl+C 를 누른다." -ForegroundColor Cyan
Write-Host ""
& $VenvPython -m uvicorn app.main:app --host 127.0.0.1 --port 8000
