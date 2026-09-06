# ---------------------------------------------------------------------------
# threads-auto 운영용 이미지
#   docker build -t threads-auto .
#   docker run -d --env-file .env -p 8000:8000 -v $(pwd)/data:/app/data threads-auto
# ---------------------------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Seoul

WORKDIR /app

# 타임존 데이터(스케줄러가 Asia/Seoul 을 쓴다)와 헬스체크용 curl
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata curl \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY tests ./tests
COPY pytest.ini .

# root 로 돌리지 않는다
RUN useradd --create-home --uid 10001 appuser \
 && mkdir -p /app/data /app/logs \
 && chown -R appuser:appuser /app
USER appuser

VOLUME ["/app/data", "/app/logs"]
EXPOSE 8000

HEALTHCHECK --interval=60s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://localhost:8000/healthz || exit 1

# 워커는 1개만 띄운다. 여러 워커를 쓰면 스케줄러가 중복 실행돼 같은 글이 두 번 올라간다.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
