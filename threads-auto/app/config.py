"""환경변수 로딩(.env). 외부 설정은 전부 여기서만 읽는다."""
from __future__ import annotations

import base64
import hashlib
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---------------- 앱 ----------------
    app_name: str = "threads-auto"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    public_base_url: str = "http://localhost:8000"
    timezone: str = "Asia/Seoul"
    log_level: str = "INFO"
    log_dir: str = "./logs"

    secret_key: str = "dev-only-insecure-secret-key-change-me"
    token_encryption_key: str = ""

    # ---------------- 관리자 ----------------
    admin_username: str = "admin"
    admin_password: str = "change-this-password"
    access_token_expire_minutes: int = 720

    # ---------------- DB ----------------
    database_url: str = "sqlite:///./data/threads_auto.db"

    # ---------------- Threads API ----------------
    threads_app_id: str = ""
    threads_app_secret: str = ""
    threads_access_token: str = ""
    threads_user_id: str = ""
    threads_api_version: str = "v1.0"
    threads_graph_base: str = "https://graph.threads.net"
    threads_auth_base: str = "https://threads.net"
    threads_scopes: str = (
        "threads_basic,threads_content_publish,threads_manage_replies,threads_delete"
    )
    threads_media_wait_seconds: int = 8
    threads_http_timeout: int = 30

    # ---------------- AI ----------------
    ai_provider: str = "template"
    ai_temperature: float = 0.95
    ai_max_generation_attempts: int = 4
    ai_timeout: int = 60
    ai_daily_call_limit: int = 200

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen2.5:7b"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # ---------------- 임베딩 ----------------
    embedding_provider: str = "local"
    gemini_embedding_model: str = "text-embedding-004"
    openai_embedding_model: str = "text-embedding-3-small"

    # ---------------- 자동 게시 기본값 ----------------
    autopost_enabled: bool = True
    daily_post_limit: int = 5
    min_interval_minutes: int = 120
    post_window_start: str = "08:00"
    post_window_end: str = "23:00"
    schedule_mode: str = "fixed"
    fixed_post_times: str = "08:30,12:30,18:30,21:30"
    queue_target_size: int = 30
    queue_min_size: int = 10
    max_consecutive_failures: int = 3
    max_publish_retries: int = 3
    similarity_threshold: float = 0.82
    # 웹 워커를 여러 개 띄울 때는 한 프로세스에서만 True 로 둬야 중복 게시가 없다.
    scheduler_enabled: bool = True
    tick_interval_seconds: int = 60

    # ---------------- 파생값 ----------------
    @field_validator("public_base_url")
    @classmethod
    def _strip_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def graph_url(self) -> str:
        """버전이 붙은 Graph API 기본 주소."""
        return f"{self.threads_graph_base.rstrip('/')}/{self.threads_api_version}"

    @property
    def oauth_redirect_uri(self) -> str:
        return f"{self.public_base_url}/oauth/threads/callback"

    @property
    def scope_list(self) -> list[str]:
        return [s.strip() for s in self.threads_scopes.split(",") if s.strip()]

    @property
    def encryption_key(self) -> bytes:
        """토큰 암호화 키. 미지정이면 SECRET_KEY 에서 결정적으로 파생한다."""
        raw = self.token_encryption_key or self.secret_key
        return hashlib.sha256(raw.encode("utf-8")).digest()

    @property
    def encryption_key_b64(self) -> str:
        return base64.urlsafe_b64encode(self.encryption_key).decode()

    @property
    def log_path(self) -> Path:
        p = Path(self.log_dir)
        if not p.is_absolute():
            p = BASE_DIR / p
        return p

    @property
    def uses_paid_ai(self) -> bool:
        """유료 과금이 발생할 수 있는 구성인지 알려준다(대시보드 경고용)."""
        return self.ai_provider.lower() == "openai" or self.embedding_provider.lower() == "openai"


class ConfigError(RuntimeError):
    """.env 를 읽지 못했을 때. 원인을 바로 알 수 있게 메시지를 다듬는다."""


@lru_cache
def get_settings() -> Settings:
    env_path = BASE_DIR / ".env"
    try:
        return Settings()
    except UnicodeDecodeError as exc:
        # 메모장에서 'ANSI'(cp949)로 저장하면 여기서 걸린다.
        raise ConfigError(
            f"{env_path} 를 UTF-8 로 읽지 못했다.\n"
            "메모장에서 저장할 때 인코딩을 'UTF-8' 로 바꿔 다시 저장한다.\n"
            "  (메모장 → 다른 이름으로 저장 → 인코딩: UTF-8)\n"
            "PowerShell 로 고치려면:\n"
            "  Get-Content .env | Set-Content -Encoding utf8 .env.fixed; "
            "Move-Item -Force .env.fixed .env"
        ) from exc
    except ValidationError as exc:
        raise ConfigError(
            f"{env_path} 의 값이 잘못됐다.\n{exc}\n"
            "숫자 항목에 글자가 들어갔거나, 값에 따옴표가 잘못 붙었는지 확인한다."
        ) from exc


settings = get_settings()
