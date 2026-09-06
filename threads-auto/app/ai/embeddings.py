"""임베딩. 기본값은 외부 호출이 없는 로컬 방식이라 요금이 0원이다."""
from __future__ import annotations

import abc

import httpx

from app.config import settings
from app.logging_config import get_logger
from app.utils.text import cosine, hash_vector

logger = get_logger("ai.embeddings")

LOCAL_DIM = 512


class Embedder(abc.ABC):
    name = "base"
    is_paid = False

    @abc.abstractmethod
    def embed(self, text: str) -> list[float] | None:
        ...

    @staticmethod
    def similarity(a: list[float] | None, b: list[float] | None) -> float:
        return cosine(a, b)


class LocalEmbedder(Embedder):
    """해싱 트릭 기반. 외부 API 를 쓰지 않는다."""

    name = "local"
    is_paid = False

    def embed(self, text: str) -> list[float]:
        return hash_vector(text, dim=LOCAL_DIM)


class GeminiEmbedder(Embedder):
    """Gemini 무료 임베딩 API."""

    name = "gemini"
    is_paid = False

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def embed(self, text: str) -> list[float] | None:
        if not self.api_key:
            logger.warning("GEMINI_API_KEY 가 없어 로컬 임베딩으로 대체한다.")
            return LocalEmbedder().embed(text)
        url = (
            "https://generativelanguage.googleapis.com/v1beta/"
            f"models/{self.model}:embedContent"
        )
        try:
            resp = httpx.post(
                url,
                headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                json={"model": f"models/{self.model}", "content": {"parts": [{"text": text}]}},
                timeout=settings.ai_timeout,
            )
            resp.raise_for_status()
            return resp.json()["embedding"]["values"]
        except Exception as exc:  # 임베딩 실패로 게시 파이프라인이 멈추면 안 된다
            logger.warning("Gemini 임베딩 실패 → 로컬 임베딩으로 대체: %s", exc)
            return LocalEmbedder().embed(text)


class OpenAIEmbedder(Embedder):
    """OpenAI 유료 임베딩. EMBEDDING_PROVIDER=openai 로 명시해야만 쓰인다."""

    name = "openai"
    is_paid = True

    def __init__(self, api_key: str, model: str, base_url: str) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")

    def embed(self, text: str) -> list[float] | None:
        if not self.api_key:
            logger.warning("OPENAI_API_KEY 가 없어 로컬 임베딩으로 대체한다.")
            return LocalEmbedder().embed(text)
        try:
            resp = httpx.post(
                f"{self.base_url}/embeddings",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model, "input": text},
                timeout=settings.ai_timeout,
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
        except Exception as exc:
            logger.warning("OpenAI 임베딩 실패 → 로컬 임베딩으로 대체: %s", exc)
            return LocalEmbedder().embed(text)


def build_embedder(name: str | None = None) -> Embedder:
    key = (name or settings.embedding_provider or "local").strip().lower()
    if key == "gemini":
        return GeminiEmbedder(settings.gemini_api_key, settings.gemini_embedding_model)
    if key == "openai":
        return OpenAIEmbedder(
            settings.openai_api_key, settings.openai_embedding_model, settings.openai_base_url
        )
    return LocalEmbedder()
