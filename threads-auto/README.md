# threads-auto

Threads(스레드) 계정을 **24시간 자동으로 운영**하는 프로그램이다.
AI가 글을 만들고 → 검사하고 → 예약하고 → 정해진 시각에 Threads 공식 API로 게시한다.
내 PC가 꺼져 있어도 클라우드 서버에서 계속 돌아간다.

> **비용**: 기본 설정은 **요금이 0원**이다.
> Threads API는 무료이고, AI는 `template`(LLM 미사용) / `gemini`·`groq`(무료 티어) /
> `ollama`(내 서버 로컬)를 쓸 수 있다. OpenAI는 **직접 선택해야만** 켜진다.

---

## 목차

1. [무엇을 할 수 있나](#1-무엇을-할-수-있나)
2. [전체 아키텍처](#2-전체-아키텍처)
3. [Threads 공식 API 지원 범위](#3-threads-공식-api-지원-범위-중요)
4. [프로젝트 구조](#4-프로젝트-구조)
5. [설치와 실행 — Windows](#5-설치와-실행--windows-개발용)
6. [설치와 실행 — Linux 서버](#6-설치와-실행--linux-서버-운영용)
7. [Meta 개발자 설정 + OAuth 연결](#7-meta-개발자-설정--oauth-연결)
8. [AI 설정 (무료로 쓰는 법)](#8-ai-설정-무료로-쓰는-법)
9. [자동 게시 설정](#9-자동-게시-설정)
10. [Docker 배포](#10-docker-배포)
11. [클라우드 서버 배포 (무료 24시간)](#11-클라우드-서버-배포-무료-24시간)
12. [정상 작동 확인 테스트](#12-정상-작동-확인-테스트)
13. [문제 해결 — 로그와 대처](#13-문제-해결--로그와-대처)
14. [안전장치 정리](#14-안전장치-정리)
15. [테스트 실행](#15-테스트-실행)

---

## 1. 무엇을 할 수 있나

| 기능 | 구현 위치 |
|---|---|
| Threads 공식 API로 게시 | `app/threads/client.py` |
| AI 콘텐츠 자동 생성 | `app/ai/` |
| 카테고리에서 주제 자동 선정 | `app/ai/generator.py` |
| 게시 예약 + 정해진 시각 자동 게시 | `app/services/scheduling.py`, `app/scheduler/` |
| 하루 게시 개수 제한 | `app/services/publisher.py` |
| 게시글 DB 저장 | `app/models/content.py` |
| 중복/유사 글 자동 폐기 | `app/services/dedupe.py` |
| API 오류 자동 재시도 | `app/services/publisher.py` |
| 재시작 후에도 예약 유지 | 예약을 DB에 저장 (`content_items.scheduled_at`) |
| 성공/실패 로그 | `app/models/logs.py` + `logs/publish.log` |
| 관리자 페이지 | `app/templates/`, `app/static/` |
| 즉시 게시 / 예약 취소 / 삭제 | `app/api/routes_content.py` |
| 백그라운드 상시 실행 | Docker `restart: unless-stopped` 또는 systemd |

---

## 2. 전체 아키텍처

```
                      ┌──────────────────────────────┐
   브라우저 ───────────▶│  FastAPI (관리자 페이지 + API) │
   (관리자)            └───────────────┬──────────────┘
                                      │
                       ┌──────────────┴───────────────┐
                       │                              │
              ┌────────▼────────┐            ┌────────▼─────────┐
              │  APScheduler    │            │   서비스 계층      │
              │  (백그라운드)     │            │  pipeline         │
              │  · 1분 tick     │───────────▶│  publisher        │
              │  · 예약 배정     │            │  scheduling       │
              │  · 큐 충전       │            │  dedupe/quality   │
              │  · 토큰 갱신     │            │  moderation       │
              └─────────────────┘            └────────┬──────────┘
                                                      │
                        ┌─────────────────────────────┼──────────────┐
                        │                             │              │
                ┌───────▼────────┐          ┌─────────▼──────┐  ┌────▼─────┐
                │  AI 프로바이더   │          │ Threads Graph  │  │ Database │
                │ template/gemini│          │ API (공식)      │  │ SQLite / │
                │ groq/ollama/…  │          │ graph.threads. │  │ Postgres │
                └────────────────┘          │ net/v1.0       │  └──────────┘
                                            └────────────────┘
```

### 콘텐츠 파이프라인

```
[주제 선택]      카테고리를 가중치로 뽑는다
    ↓
[AI 생성]        포맷 10종 중 하나를 랜덤 선택 → 프롬프트 조립 → LLM 호출
    ↓
[금칙어/위험표현] 금칙어 차단, 개인정보 자동 삭제, 미확인 사실 표현 감지
    ↓
[중복 검사]      해시 완전일치 + 어휘(Jaccard/SimHash) + 내용어 겹침 + 임베딩
    ↓
[품질 검사]      길이 / 후킹 / 문장 길이 / AI 티 / 줄바꿈 / 반복 / 댓글 유도
    ↓
[큐 등록]        QUEUED (또는 출처 확인 필요 시 NEEDS_REVIEW)
    ↓
[예약 배정]      fixed 또는 random 모드로 슬롯 계산 → scheduled_at 저장
    ↓
[예약 시각 도착]  스케줄러가 1분마다 확인
    ↓
[Threads 게시]   컨테이너 생성 → (대기) → 발행 → permalink 조회
    ↓
[결과 저장]      POSTED / FAILED, media_id, permalink
    ↓
[로그]           PostLog(요청·응답·오류코드·재시도) + publish.log
```

### 상태값

`DRAFT → QUEUED → SCHEDULED → POSTING → POSTED`
중간에 `NEEDS_REVIEW`(승인 대기), `FAILED`(실패), `CANCELLED`(취소), `REJECTED`(검사 폐기)로 빠질 수 있다.

---

## 3. Threads 공식 API 지원 범위 (중요)

Meta 공식 문서(<https://developers.facebook.com/docs/threads>) 기준으로만 구현했다.
**없는 엔드포인트는 만들지 않았다.**

### 지원하는 것

| 기능 | 엔드포인트 | 비고 |
|---|---|---|
| OAuth 인가 | `GET {THREADS_AUTH_BASE}/oauth/authorize` | |
| 단기 토큰 교환 | `POST graph.threads.net/oauth/access_token` | 약 1시간 |
| 장기 토큰 교환 | `GET /access_token?grant_type=th_exchange_token` | 60일 |
| 토큰 갱신 | `GET /refresh_access_token?grant_type=th_refresh_token` | 만료 전에만 가능 |
| 사용자 조회 | `GET /me` | user id 확인 |
| 컨테이너 생성 | `POST /{user-id}/threads` | TEXT / IMAGE / VIDEO / CAROUSEL |
| 게시 | `POST /{user-id}/threads_publish` | |
| 링크 첨부 | 컨테이너의 `link_attachment` | **TEXT 타입에서만** |
| 게시물 조회 | `GET /{media-id}`, `GET /{user-id}/threads` | |
| **게시물 삭제** | `DELETE /{media-id}` | `threads_delete` 권한 · **24시간 100회** |
| 게시 쿼터 조회 | `GET /{user-id}/threads_publishing_limit` | **24시간 250건** |

### 현재 공식 API에서 지원하지 않는 것

| 기능 | 상태 | 이 프로그램의 대체 방법 |
|---|---|---|
| **게시물 수정(edit)** | ❌ 미지원 | **삭제 후 재게시**(`/replace`). 좋아요·댓글은 사라진다 |
| **서버측 예약 게시** | ❌ 미지원 | 이 프로그램의 스케줄러가 시각을 맞춰 직접 호출 |
| **초안(draft) 저장** | ❌ 미지원 | 초안은 이 프로그램 DB에만 저장 |
| 좋아요 / 팔로우 | ❌ 미지원 | 대체 없음 |

코드에서도 `ThreadsClient.edit_media()` / `schedule_post()`를 호출하면
`ThreadsNotSupportedError`를 던져 착각할 여지를 없앴다.

### API 버전

Meta가 버전을 올릴 수 있으므로 `.env`에서 관리한다.

```
THREADS_API_VERSION=v1.0
THREADS_GRAPH_BASE=https://graph.threads.net
THREADS_AUTH_BASE=https://threads.net
```

### Rate limit 대응

- 로컬: 하루 게시 개수 제한 + 최소 게시 간격
- 원격: `threads_publishing_limit`을 6시간마다 조회해 대시보드에 표시
- `429` / code 4·17·32·613 등은 **재시도 가능 오류**로 분류해 지수 백오프(2 → 10 → 30 → 90분)

---

## 4. 프로젝트 구조

```
threads-auto/
├── app/
│   ├── main.py                 FastAPI 진입점, 예외 처리, 보안 헤더
│   ├── config.py               .env 로딩 (모든 환경변수는 여기서만 읽는다)
│   ├── database.py             SQLAlchemy 엔진/세션 (SQLite ↔ PostgreSQL)
│   ├── bootstrap.py            최초 구동 시 관리자·카테고리·프롬프트 심기
│   ├── security.py             JWT 쿠키, CSRF, 보안 헤더
│   ├── logging_config.py       파일 + 콘솔 로깅
│   ├── models/                 DB 모델
│   │   ├── base.py             UTCDateTime (시각을 항상 UTC로 통일)
│   │   ├── content.py          ContentItem (큐·예약·게시결과 전부)
│   │   ├── category.py         Category
│   │   ├── account.py          ThreadsAccount (토큰 암호화 저장)
│   │   ├── setting.py          AppSetting / PromptTemplate / BannedWord
│   │   ├── logs.py             PostLog / AIGenerationLog / SystemEvent
│   │   └── user.py             AdminUser
│   ├── schemas/common.py       요청·응답 스키마 (Pydantic)
│   ├── api/
│   │   ├── deps.py             인증·CSRF 의존성
│   │   ├── routes_auth.py      로그인/로그아웃
│   │   ├── routes_content.py   생성·예약·즉시게시·취소·삭제·교체
│   │   ├── routes_categories.py 카테고리·금칙어·프롬프트
│   │   ├── routes_system.py    대시보드·설정·로그·OAuth·헬스체크
│   │   └── routes_pages.py     HTML 페이지
│   ├── services/
│   │   ├── pipeline.py         생성 파이프라인 전체
│   │   ├── publisher.py        게시 실행 + 재시도 + 안전장치
│   │   ├── scheduling.py       예약 슬롯 계산·배정·취소
│   │   ├── dedupe.py           중복 검사
│   │   ├── quality.py          품질 검사
│   │   ├── moderation.py       금칙어·개인정보·미확인 사실
│   │   └── settings_service.py 런타임 설정 + 서킷 브레이커
│   ├── ai/
│   │   ├── generator.py        주제 선택 → 호출 → 파싱
│   │   ├── prompts.py          기본 프롬프트, 글 포맷 10종, 기본 카테고리
│   │   ├── embeddings.py       local / gemini / openai
│   │   └── providers/          template · gemini · openai호환 · mock
│   ├── threads/
│   │   ├── client.py           Threads Graph API 클라이언트
│   │   ├── oauth.py            OAuth 흐름
│   │   ├── token_manager.py    토큰 암호화 저장·자동 갱신
│   │   └── errors.py           오류 분류(재시도 여부 결정)
│   ├── scheduler/
│   │   ├── manager.py          APScheduler 구성
│   │   └── jobs.py             tick / 예약배정 / 큐충전 / 토큰갱신 / 쿼터확인
│   ├── utils/                  text · pii · crypto · timeutil
│   ├── templates/              관리자 페이지 HTML
│   └── static/                 CSS / JS
├── scripts/check_env.py        실행 전 자가 점검 (권장: 실행 전에 한 번)
├── tests/                      128개 테스트 + Threads Mock API
├── deploy/                     systemd · nginx · Windows 실행(.ps1/.bat) · 백업
├── .env.example
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── README.md
```

---

## 5. 설치와 실행 — Windows (개발용)

### 5-0. 가장 빠른 방법 (자동 스크립트)

PowerShell을 열고 프로젝트 폴더에서 한 줄만 실행하면 된다.
가상환경 생성 → 패키지 설치 → `.env` 생성(SECRET_KEY 자동 발급) → 자가 점검 → 서버 실행까지 전부 한다.

```powershell
powershell -ExecutionPolicy Bypass -File .\deploy\run_windows.ps1
```

아래는 이걸 수동으로 하나씩 하는 방법이다.

### 5-1. Python 설치

<https://www.python.org/downloads/> 에서 **Python 3.12**를 받는다.
설치 화면에서 **"Add python.exe to PATH"를 반드시 체크**한다.

> **버전 주의**
> - **3.11 미만**: `enum.StrEnum`이 없어 실행되지 않는다. 프로그램이 시작 시 명확히 알려준다.
> - **3.14 이상**: `pydantic-core` / `bcrypt`의 Windows 휠이 아직 없을 수 있어
>   `pip install`이 컴파일을 시도하다 실패한다. **3.12를 권장**한다.

확인:
```powershell
python --version
py -0            # 설치된 파이썬 목록
```

### 5-2. 프로젝트 준비

```powershell
cd C:\projects
git clone <이 저장소 주소>
cd <저장소이름>\threads-auto
```

> ⚠️ **반드시 `threads-auto` 폴더 안으로 들어가야 한다.**
> 저장소 루트에도 `app` 폴더가 있어서(다른 프로젝트), 루트에서 실행하면
> `ERROR: Error loading ASGI app. Could not import module "app.main".`
> 이 뜬다. `dir`을 쳤을 때 `requirements.txt`가 보이는 위치가 맞다.

### 5-3. 가상환경 + 패키지

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

> `.venv\Scripts\python.exe`를 직접 부르므로 **`Activate.ps1`을 실행할 필요가 없다.**
> PowerShell 실행 정책(`이 시스템에서 스크립트를 실행할 수 없으므로`) 오류를 아예 피한다.
> 굳이 활성화하려면:
> ```powershell
> Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
> .\.venv\Scripts\Activate.ps1
> ```

### 5-4. .env 설정 (선택)

**`.env`가 없어도 실행된다.** 기본값(SQLite + `template` AI + 무료 구성)으로 돌아가고,
시작 로그에 "SECRET_KEY가 예시값 그대로다" 경고가 뜬다.
제대로 쓰려면 만든다.

```powershell
copy .env.example .env
.\.venv\Scripts\python.exe -c "import secrets;print(secrets.token_urlsafe(48))"
notepad .env
```

`SECRET_KEY`와 `ADMIN_PASSWORD`를 바꾼다.

> ⚠️ **메모장 저장 시 인코딩을 반드시 `UTF-8`로 둔다.**
> `.env.example`에 한글 주석이 있어서 `ANSI`(cp949)로 저장하면 실행 시 오류가 난다.
> 이미 그렇게 저장했다면:
> ```powershell
> Get-Content .env | Set-Content -Encoding utf8 .env.fixed
> Move-Item -Force .env.fixed .env
> ```

### 5-5. DB 생성

**첫 실행 때 자동으로 만들어진다.** `data\`와 `logs\` 폴더도 자동 생성된다.
미리 만들고 싶으면:

```powershell
.\.venv\Scripts\python.exe -c "from app import bootstrap; bootstrap.run()"
```

### 5-6. 실행 전 자가 점검 (권장)

서버를 띄우기 전에 지금 상태로 실행 가능한지 항목별로 확인한다.

```powershell
.\.venv\Scripts\python.exe scripts\check_env.py
```

점검 항목: 프로젝트 위치 · 파이썬 버전 · 가상환경 · 의존성 · 타임존 데이터 ·
`.env` 인코딩 · `app.main:app` import · DB 초기화 · 초기 데이터 · 포트 · 페이지 응답 · 로그인.
문제가 있으면 **원인과 해결 명령까지** 같이 출력한다.

### 5-7. 서버 실행

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

가상환경을 활성화했다면 요청하신 형태 그대로도 된다.

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

정상 기동 시 로그:

```
threads-auto 기동. 환경=development 타임존=Asia/Seoul
AI 프로바이더=template / 임베딩=local
무료 구성이다. 외부 AI 요금이 발생하지 않는다.
스케줄러 시작 (타임존 Asia/Seoul, 등록 잡 7개, tick 60초)
INFO:     Uvicorn running on http://127.0.0.1:8000
```

### 5-8. 관리자 페이지 접속

브라우저에서 <http://127.0.0.1:8000> 을 연다.
로그인하지 않았으면 `/login`으로 자동 이동한다.
`.env`의 `ADMIN_USERNAME` / `ADMIN_PASSWORD`로 로그인한다
(`.env`를 안 만들었다면 기본값 `admin` / `change-this-password`).

### 5-9. Windows 실행 오류 대처표

| 화면에 뜨는 오류 | 원인 | 해결 |
|---|---|---|
| `Could not import module "app.main"` | 폴더 위치가 잘못됨 | `cd`로 `threads-auto` 폴더로 이동 (`dir`에 `requirements.txt`가 보여야 함) |
| `No module named uvicorn` | 가상환경이 아닌 전역 파이썬으로 실행 | `.\.venv\Scripts\python.exe -m uvicorn ...` 처럼 전체 경로로 실행 |
| `cannot import name 'StrEnum' from 'enum'` | Python 3.10 이하 | Python 3.12 설치 후 `py -3.12 -m venv .venv` 로 가상환경 재생성 |
| `error: Microsoft Visual C++ 14.0 or greater is required` (pip 설치 중) | Python 3.14 등에서 휠이 없어 소스 빌드 시도 | Python 3.12 로 가상환경을 다시 만든다 |
| `Activate.ps1 ... 실행할 수 없습니다` | PowerShell 실행 정책 | 활성화하지 말고 `.\.venv\Scripts\python.exe`를 직접 부른다 |
| `UnicodeDecodeError` (기동 즉시) | `.env`를 메모장 ANSI로 저장 | 위 5-4의 `Set-Content -Encoding utf8` 명령으로 변환 |
| `ZoneInfoNotFoundError: 'Asia/Seoul'` | `tzdata` 미설치 | `.\.venv\Scripts\python.exe -m pip install tzdata` |
| `[Errno 10048] ... 각 소켓 주소에 대해 하나의 사용만이...` | 포트 8000 사용 중 | `--port 8001` 로 바꾸거나 `netstat -ano \| findstr :8000` → `taskkill /PID <숫자> /F` |
| 한글 로그가 `???`로 깨짐 | 콘솔 인코딩 | `$env:PYTHONUTF8="1"` 후 실행 (프로그램이 자동 보정도 한다) |
| 방화벽 허용 창이 뜸 | `--host 0.0.0.0` 사용 | 로컬 개발은 `--host 127.0.0.1` 을 쓴다 |

> **`--reload` 주의**: `--reload`를 붙이면 파일이 바뀔 때마다 재기동되면서
> 스케줄러도 재시작된다. 개발 중에는 괜찮지만, 실제로 게시를 돌릴 때는 붙이지 않는다.

> ⚠️ **Windows PC에서 실행하면 PC를 끄는 순간 자동 게시도 멈춘다.**
> 실제 운영은 반드시 [클라우드 서버](#11-클라우드-서버-배포-무료-24시간)에 올린다.

## 6. 설치와 실행 — Linux 서버 (운영용)

Ubuntu 22.04/24.04 기준이다.

```bash
# 1) 패키지
sudo apt update
sudo apt install -y python3.11 python3.11-venv python3-pip git sqlite3

# 2) 코드
cd ~
git clone <이 저장소 주소>
cd threads-auto

# 3) 가상환경
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 4) 설정
cp .env.example .env
python -c "import secrets;print('SECRET_KEY='+secrets.token_urlsafe(48))"
nano .env      # SECRET_KEY, ADMIN_PASSWORD, PUBLIC_BASE_URL 등을 채운다

# 5) DB
python -c "from app import bootstrap; bootstrap.run()"

# 6) 실행 테스트
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 백그라운드 상시 실행 (systemd)

```bash
sudo cp deploy/threads-auto.service /etc/systemd/system/
sudo nano /etc/systemd/system/threads-auto.service   # User/WorkingDirectory 경로 수정
sudo systemctl daemon-reload
sudo systemctl enable --now threads-auto

sudo systemctl status threads-auto     # 상태 확인
journalctl -u threads-auto -f          # 실시간 로그
```

`Restart=always`라서 프로그램이 죽어도 자동으로 다시 뜨고,
`enable`했으므로 **서버가 재부팅돼도 자동으로 시작**된다.

---

## 7. Meta 개발자 설정 + OAuth 연결

### 7-1. Threads 앱 만들기

1. <https://developers.facebook.com/apps> 접속 → **앱 만들기**
2. 사용 사례에서 **"Threads API 액세스"** 선택
3. 앱 대시보드 → **Threads API** 설정으로 이동

### 7-2. 권한(스코프) 요청

이 프로그램이 쓰는 권한이다.

| 스코프 | 용도 | 필수 |
|---|---|---|
| `threads_basic` | 프로필·게시물 조회 | 필수 |
| `threads_content_publish` | 게시 | 필수 |
| `threads_manage_replies` | 답글 관리 | 선택 |
| `threads_delete` | 게시물 삭제 | 선택(삭제 기능을 쓸 때) |

`.env`의 `THREADS_SCOPES`에서 조정한다.

### 7-3. 리디렉션 URI 등록

Threads API 설정의 **Redirect Callback URLs**에 아래 주소를 **정확히** 등록한다.

```
https://내도메인/oauth/threads/callback
```

- Meta는 **HTTPS만** 허용한다. 로컬 개발이면 `ngrok http 8000` 같은 터널을 쓴다.
- `.env`의 `PUBLIC_BASE_URL`이 이 주소의 앞부분과 **정확히 같아야 한다**
  (`https://내도메인`, 끝에 `/` 없이).

### 7-4. .env에 앱 정보 넣기

```
THREADS_APP_ID=1234567890
THREADS_APP_SECRET=abcdef...
PUBLIC_BASE_URL=https://내도메인
```

### 7-5. 연결

1. 관리자 페이지 → **설정 · 연결**
2. **"Threads 로 로그인해서 연결"** 클릭
3. Threads 로그인 → 권한 승인
4. 돌아오면 "연결됨 · @계정명"이 뜬다

프로그램이 자동으로 **단기 토큰 → 장기 토큰(60일)** 교환까지 처리하고,
토큰은 **암호화해서 DB에 저장**한다.

### 7-6. 토큰 만료 주의

- 장기 토큰은 **60일**이고, **만료된 뒤에는 갱신할 수 없다**(재연결 필요).
- 이 프로그램은 매일 04:10에 갱신을 시도하고, 만료 10일 전부터 실제로 갱신한다.
- 서버를 60일 넘게 꺼두면 재연결해야 한다.

### 7-7. OAuth 없이 빠르게 테스트하기

Meta 앱 대시보드에서 토큰을 직접 발급했다면 `.env`에 넣어 바로 쓸 수 있다.

```
THREADS_ACCESS_TOKEN=THQVJ...
THREADS_USER_ID=1234567890
```

---

## 8. AI 설정 (무료로 쓰는 법)

`.env`의 `AI_PROVIDER` 하나로 갈아끼운다. 관리자 페이지에서도 바꿀 수 있다.

| 값 | 요금 | 키 필요 | 품질 | 설명 |
|---|---|---|---|---|
| `template` | **0원** | 불필요 | 낮음 | LLM을 아예 안 쓴다. 카테고리 소재 + 포맷 10종을 조합. 인터넷도 불필요 |
| `gemini` | **0원**(무료 티어) | 필요 | 높음 | <https://aistudio.google.com/apikey> — **가장 추천** |
| `groq` | **0원**(무료 티어) | 필요 | 높음 | <https://console.groq.com/keys> — 매우 빠름 |
| `openrouter` | `:free` 모델이면 **0원** | 필요 | 중~높음 | <https://openrouter.ai/keys> |
| `ollama` | **0원** | 불필요 | 중 | 내 서버에서 로컬 실행. 램 8GB 이상 권장 |
| `openai` | **유료** | 필요 | 높음 | 직접 선택해야만 켜진다 |
| `mock` | 0원 | 불필요 | — | 테스트용 |

**추천: `gemini`** (무료 쿼터가 넉넉하고 한국어 품질이 좋다)

```
AI_PROVIDER=gemini
GEMINI_API_KEY=AIza...
GEMINI_MODEL=gemini-2.0-flash
```

### 무료 쿼터 보호

```
AI_DAILY_CALL_LIMIT=200     # 하루 AI 호출 상한. 넘으면 생성을 멈춘다. 0=무제한
```

### 중복 검사(임베딩)

| 값 | 요금 | 정확도 |
|---|---|---|
| `local` (기본) | **0원** | 완전 동일·거의 동일한 글은 확실히 잡는다. **표현만 바꿔 쓴 글은 못 잡는다** |
| `gemini` | **0원**(무료 티어) | 의미가 같은 글도 잡는다. **추천** |
| `openai` | 유료 | 의미 비교 |

`local` 모드에서 표현만 바꾼 글까지 잡고 싶으면 `SIMILARITY_THRESHOLD`를
`0.82` → `0.45` 정도로 낮춘다. 대신 서로 다른 글을 중복으로 오판할 수 있다.
**정확한 의미 중복 검사가 필요하면 `EMBEDDING_PROVIDER=gemini`가 정답이다(무료).**

### 프롬프트 수정

관리자 페이지 → **카테고리 · 프롬프트**에서 system/user 프롬프트를 직접 고친다.
DB에 저장되므로 재배포 없이 즉시 반영된다.

---

## 9. 자동 게시 설정

관리자 페이지 → **설정 · 연결**에서 조정한다.

### 게시 시각

**fixed 모드** — 정해진 시각
```
스케줄 모드: fixed
고정 시각: 08:30,12:30,18:30,21:30
하루 게시 개수: 4
```

**random 모드** — 시간대 안에서 랜덤
```
스케줄 모드: random
랜덤 시작: 08:00
랜덤 종료: 23:00
하루 게시 개수: 5
최소 게시 간격: 120     ← 최소 2시간 간격 보장
```

### 콘텐츠 큐

```
큐 목표 개수: 30      ← 이만큼 미리 만들어 둔다
큐 최소 개수: 10      ← 이 아래로 떨어지면 자동 생성
```

스케줄러가 매시 07분·37분에 큐를 확인하고 부족하면 채운다.

### 카테고리

관리자 페이지 → **카테고리 · 프롬프트**에서 추가/삭제한다.

- **가중치**: 클수록 자주 선택된다
- **일일 한도**: 이 카테고리에서 하루 몇 개까지 (0 = 무제한)
- **출처 확인 필요**: 켜면 자동 게시하지 않고 `NEEDS_REVIEW`로 보낸다.
  사람이 확인 후 **승인**해야 게시된다. 연예/뉴스/재테크에 켜두는 것을 권장한다.
- **소재**: `/`로 구분해 나열하면 AI가 이 안에서 주제를 고른다

---

## 10. Docker 배포

```bash
# 1) 설정
cp .env.example .env
nano .env

# 2) 실행
docker compose up -d

# 3) 확인
docker compose ps
docker compose logs -f app
curl http://localhost:8000/healthz
```

- `restart: unless-stopped` → 컨테이너가 죽거나 서버가 재부팅돼도 자동으로 다시 뜬다
- `./data`, `./logs`를 볼륨으로 마운트하므로 컨테이너를 지워도 DB와 로그는 남는다

### 업데이트

```bash
git pull
docker compose build
docker compose up -d
```

### PostgreSQL로 전환

```bash
# 1) requirements.txt 의 psycopg 주석 해제
# 2) .env
DATABASE_URL=postgresql+psycopg://threads:비밀번호@db:5432/threads_auto
# 3) 실행
docker compose --profile postgres up -d
```

ORM(SQLAlchemy)을 쓰므로 **코드 수정 없이** `DATABASE_URL`만 바꾸면 된다.

> ⚠️ **워커는 1개만 띄운다.** `--workers 2` 이상으로 올리면 스케줄러가 프로세스마다 돌아
> 같은 글이 여러 번 게시된다. 꼭 늘려야 하면 한 프로세스만 `SCHEDULER_ENABLED=true`로 둔다.

---

## 11. 클라우드 서버 배포 (무료 24시간)

**내 PC가 꺼져 있어도 자동 게시되게 하려면 클라우드 서버가 반드시 필요하다.**

### 무료로 24시간 돌릴 수 있는 선택지

| 서비스 | 무료 조건 | 24시간 상시 | 추천도 |
|---|---|---|---|
| **Oracle Cloud Always Free** | ARM 4코어/24GB 또는 AMD 1코어/1GB, **영구 무료** | ✅ | ★★★★★ |
| **Google Cloud e2-micro** | 미국 리전 1대 무료 (한도 내) | ✅ | ★★★★ |
| **Fly.io** | 소규모 무료 한도 | ✅ | ★★★ |
| **Railway** | 매월 크레딧 소진 시 중지 | ⚠️ | ★★ |
| **Render 무료 웹서비스** | 15분 무요청 시 **잠든다** → 자동 게시가 멈춤 | ❌ | ★ |

> Render 무료 티어는 **슬립 때문에 이 용도에 부적합하다.**
> 반드시 상시 구동되는 VM(Oracle/GCP)이나 Fly.io를 쓴다.

### 11-1. Oracle Cloud Always Free에 올리기 (추천)

```bash
# ── 로컬에서 ──
# 1) Oracle Cloud 가입 → Compute → Instance 생성
#    Shape: VM.Standard.A1.Flex (ARM, 1~4 OCPU / 6~24GB)  ← Always Free
#    Image: Canonical Ubuntu 24.04
#    SSH 키를 등록하고 공인 IP를 받는다

# 2) 접속
ssh ubuntu@<공인IP>
```

```bash
# ── 서버에서 ──
# 3) Docker 설치
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker

# 4) 코드 받기
git clone <이 저장소 주소>
cd threads-auto

# 5) 설정
cp .env.example .env
python3 -c "import secrets;print(secrets.token_urlsafe(48))"    # SECRET_KEY 용
nano .env
#   SECRET_KEY=...
#   ADMIN_PASSWORD=...
#   APP_ENV=production
#   PUBLIC_BASE_URL=https://내도메인
#   AI_PROVIDER=gemini
#   GEMINI_API_KEY=...

# 6) 실행
docker compose up -d
docker compose logs -f app
```

```bash
# 7) 방화벽 열기 (Oracle 은 OS 방화벽도 막혀 있다)
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save
#    + Oracle 콘솔의 VCN → 보안 목록에서도 80/443 인그레스 규칙을 추가한다
```

```bash
# 8) 도메인 + HTTPS (OAuth 에 필요)
sudo apt install -y nginx certbot python3-certbot-nginx
sudo cp deploy/nginx.conf /etc/nginx/sites-available/threads-auto
sudo nano /etc/nginx/sites-available/threads-auto     # your-domain.com 수정
sudo ln -s /etc/nginx/sites-available/threads-auto /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo certbot --nginx -d 내도메인
sudo nginx -t && sudo systemctl reload nginx
```

이후 `https://내도메인` 으로 관리자 페이지에 접속하고,
Meta 앱의 Redirect URI에 `https://내도메인/oauth/threads/callback`을 등록한다.

### 11-2. Fly.io에 올리기

```bash
curl -L https://fly.io/install.sh | sh
fly auth login
fly launch --no-deploy          # 앱 이름/리전 선택 (nrt = 도쿄)
fly volumes create data --size 1 --region nrt
```

`fly.toml`에 아래를 추가한다.

```toml
[mounts]
  source = "data"
  destination = "/app/data"

[http_service]
  internal_port = 8000
  force_https = true
  auto_stop_machines = false     # ← 중요. 자동 정지를 끄지 않으면 게시가 멈춘다
  min_machines_running = 1
```

```bash
fly secrets set SECRET_KEY=... ADMIN_PASSWORD=... GEMINI_API_KEY=... \
                PUBLIC_BASE_URL=https://앱이름.fly.dev APP_ENV=production
fly deploy
```

### 11-3. 도메인이 없을 때

Threads OAuth는 HTTPS redirect URI를 요구한다. 도메인이 없다면:

1. `PUBLIC_BASE_URL`을 Fly.io가 주는 `https://앱이름.fly.dev`로 쓰거나
2. Meta 앱 대시보드에서 토큰을 직접 발급해 `.env`의 `THREADS_ACCESS_TOKEN`에 넣는다
   (60일마다 수동 갱신 필요)

---

## 12. 정상 작동 확인 테스트

### 12-0. 자가 점검 (가장 먼저)

```bash
python scripts/check_env.py            # Windows: .\.venv\Scripts\python.exe scripts\check_env.py
```

파이썬 버전 · 의존성 · `.env` · DB 초기화 · import · 포트 · 페이지 응답 · 로그인까지
한 번에 확인하고, 실패 항목마다 해결 명령을 알려준다.
마지막에 "실행 가능하다"가 뜨면 그대로 서버를 띄우면 된다.

### 12-1. 서버가 살아 있는지

```bash
curl http://localhost:8000/healthz
# {"status":"ok","db":true,"scheduler":true,...}
```

`"scheduler": true`가 아니면 자동 게시가 안 된다. `SCHEDULER_ENABLED`를 확인한다.

### 12-2. Threads 연결 확인

관리자 페이지 → 대시보드 → **[연결 확인]**
→ `연결 정상: @계정명`이 뜨면 토큰이 살아 있다.

### 12-3. AI 생성 확인

대시보드 → **[AI 1회 테스트 생성]**
→ 프로바이더/모델과 생성된 소재가 뜬다.

### 12-4. 즉시 게시로 실제 게시 확인 (가장 확실)

1. 콘텐츠 관리 → **[AI 글 생성]** → 1개 생성
2. 생성된 글의 **[즉시 게시]** 클릭
3. 성공하면 목록에 `POSTED` 배지와 **게시물 보기** 링크가 생긴다
4. 링크를 눌러 실제 Threads에 올라갔는지 확인한다

### 12-5. 자동 게시 확인 (예약이 실제로 도는지)

가장 빠른 방법은 **2분 뒤로 예약**하고 기다리는 것이다.

1. 콘텐츠 관리 → 아무 글의 **[예약]** → 지금부터 2~3분 뒤 시각 선택
2. 설정에서 **자동 게시 사용**이 켜져 있는지 확인
3. **최소 게시 간격**을 0으로 잠시 낮춘다 (직전에 게시했다면 막힌다)
4. 예약 시각이 지나면 자동으로 `POSTED`로 바뀐다

로그로 확인:
```bash
tail -f logs/publish.log
# 2026-01-01 12:30:01 | INFO | threads.publish | 게시 성공 #12 media_id=1789... https://...
```

### 12-6. 재시작 후에도 예약이 살아 있는지

```bash
docker compose restart app        # 또는 sudo systemctl restart threads-auto
```
→ 관리자 페이지의 "다가오는 예약"이 그대로 남아 있어야 한다.
예약은 APScheduler 메모리가 아니라 **DB(`content_items.scheduled_at`)** 에 있다.

### 12-7. 자동화 테스트

```bash
pytest          # 128개 테스트 (실제 API 없이 Mock 으로 검증)
```

---

## 13. 문제 해결 — 로그와 대처

### 어디를 봐야 하나

| 위치 | 내용 |
|---|---|
| 관리자 페이지 → **로그** → 게시 로그 | Threads API 요청/응답/오류코드/재시도 횟수 |
| 관리자 페이지 → **로그** → AI 생성 로그 | 생성 성공/실패, 폐기 사유, 유사도, 유료 여부 |
| 관리자 페이지 → **로그** → 시스템 이벤트 | 자동 중지, 인증 실패, 서킷 브레이커 |
| `logs/publish.log` | 게시 전용 로그 |
| `logs/error.log` | WARNING 이상만 |
| `logs/app.log` | 전체 |
| `docker compose logs -f app` / `journalctl -u threads-auto -f` | 실시간 |

### 증상별 대처

**글이 아예 안 올라간다**
1. 대시보드에서 **자동 게시가 꺼져 있지 않은지** 확인 (중지 사유가 함께 표시된다)
2. `healthz`의 `scheduler`가 `true`인지 확인
3. 예약된 글이 있는지 확인 ("다가오는 예약")
4. 하루 한도에 도달하지 않았는지 확인
5. 최소 게시 간격에 걸리지 않았는지 확인 (로그에 "최소 간격 미충족"이 찍힌다)

**`[ThreadsAuthError] code=190`**
토큰이 만료·무효다. 프로그램이 자동 게시를 중단한다.
→ 설정 · 연결 → **Threads 로 로그인해서 연결**로 재연결 → 대시보드에서 **재개**

**`code=4 / 17 / 32 / 613` 또는 HTTP 429**
Threads rate limit이다. 자동으로 백오프 재시도한다.
→ **[게시 쿼터 조회]** 로 사용량 확인 → 하루 게시 개수를 줄인다

**`code=100` (Invalid parameter)**
본문 500자 초과, 이미지 URL 접근 불가 등이다.
게시 로그의 `response_body`에 정확한 사유가 남는다.
이미지는 **외부에서 접근 가능한 공개 URL**이어야 한다.

**"연속 3회 실패로 자동 중지됨"**
서킷 브레이커가 작동했다. 원인을 고친 뒤 대시보드 → **[재개]**.

**글이 계속 REJECTED 된다**
AI 생성 로그의 `폐기사유`를 본다.
- `duplicate` → 소재가 겹친다. 카테고리 **소재**를 더 늘린다
- `quality` → 품질 미달. `template` 프로바이더면 `gemini`로 바꾸면 크게 좋아진다

**"저장된 토큰을 복호화하지 못했다"**
`SECRET_KEY`를 바꿨다. 기존 토큰은 못 읽는다 → Threads 재연결.

**같은 글이 두 번 올라갔다**
워커/컨테이너가 2개 이상 떠 있다. 1개만 남기고,
여러 개가 필요하면 한 프로세스만 `SCHEDULER_ENABLED=true`로 둔다.

---

## 14. 안전장치 정리

| 장치 | 동작 |
|---|---|
| 하루 최대 게시 수 | 수동 게시에도 적용된다(계정 보호) |
| 최소 게시 간격 | 자동 게시에만 적용 |
| 카테고리별 일일 한도 | 카테고리 설정에서 지정 |
| Rate limit 대응 | 429/할당량 오류를 재시도 대상으로 분류 + 백오프 |
| 연속 실패 자동 중지 | 기본 3회 연속 실패 시 자동 게시 OFF |
| 인증 실패 자동 중지 | 토큰 오류 감지 즉시 OFF + 계정에 실패 표시 |
| 긴급 전체 OFF | 대시보드 **[자동게시 긴급 OFF]** 버튼 |
| 금칙어 필터 | 관리자 페이지에서 추가/삭제 |
| 개인정보 자동 제거 | 전화·이메일·주민번호·카드·계좌를 자동 마스킹 |
| 미확인 사실 차단 | "단독/속보/밝혀졌다/100% 보장" 등 감지 → 승인 대기로 |
| 출처 확인 카테고리 | 뉴스·연예 등은 사람 승인 없이는 게시되지 않음 |
| 중복 게시 방지 | 상태 잠금(POSTING) + 죽은 잠금 자동 회수 |
| AI 호출 상한 | `AI_DAILY_CALL_LIMIT`로 무료 쿼터 초과 방지 |

### 웹 보안

- 비밀번호는 **bcrypt 해시**로만 저장 (평문 저장 없음)
- 세션은 **httpOnly + SameSite=Lax 쿠키의 JWT**
- 상태 변경 요청은 **CSRF 토큰**(double-submit) 검증
- SQL은 전부 **SQLAlchemy 파라미터 바인딩** (문자열 결합 없음)
- 템플릿은 Jinja2 **자동 이스케이프**, 인라인 스크립트 없이 **CSP** 적용
- 액세스 토큰은 **Fernet 암호화** 후 저장, 로그에는 **마스킹**해서 기록
- 로그인 8회 실패 시 10분 잠금

---

## 15. 테스트 실행

```bash
pytest                      # 전체
pytest tests/test_publisher.py -v
pytest -k "중복 or dedupe"
```

실제 Threads API 없이 `tests/mock_threads.py`의 Mock 서버로 검증한다.
커버 범위: AI 생성 · 중복 검사 · 예약 생성/취소 · 큐 · 게시 성공/실패 ·
재시도 · 하루 한도 · 인증 오류 · 관리자 로그인 · CSRF · 토큰 암호화/갱신.

---

## 라이선스 / 책임

- Threads 자동화는 **Meta 플랫폼 정책**의 적용을 받는다. 스팸성 대량 게시는 계정 제재로 이어질 수 있다.
- AI가 만든 글은 **사실이 틀릴 수 있다**. 뉴스·연예·재테크 카테고리는
  **"출처 확인 필요"를 켜서 사람이 확인한 뒤 게시**하는 것을 강력히 권장한다.
