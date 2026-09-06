"""AI 콘텐츠 생성 테스트."""
from __future__ import annotations

import pytest

from app.ai.generator import ContentGenerator, GenerationError, normalize_draft, parse_output
from app.ai.providers import build_provider
from app.ai.providers.base import AIProviderError
from app.ai.providers.template import TemplateProvider
from app.models import AIGenerationLog


def test_mock_provider_generates_draft(db, mock_provider):
    gen = ContentGenerator(db, provider=mock_provider)
    draft = gen.generate()
    db.commit()

    assert draft.body
    assert draft.topic
    assert draft.provider == "mock"
    assert draft.category_name  # 카테고리가 선택돼야 한다
    assert db.query(AIGenerationLog).count() == 1


def test_template_provider_needs_no_api_key():
    """template 프로바이더는 키 없이도 동작해야 한다(무료 구성의 마지노선)."""
    provider = TemplateProvider()
    ok, msg = provider.health()
    assert ok
    assert provider.is_paid is False
    assert provider.calls_remote_api is False

    result = provider.generate(
        system="", user="",
        context={"category": "생활 정보", "topic_seeds": "냉장고 정리 / 전기요금", "format_key": "list_tip"},
    )
    assert "body" in result.text


def test_template_provider_varies_output(db):
    """같은 포맷이라도 매번 같은 글이 나오면 안 된다."""
    gen = ContentGenerator(db, provider=TemplateProvider())
    bodies = set()
    for _ in range(8):
        bodies.add(gen.generate().body)
    db.commit()
    assert len(bodies) >= 5


def test_generated_body_keeps_line_breaks(db):
    """Threads 가독성의 핵심이라 줄바꿈이 보존돼야 한다."""
    gen = ContentGenerator(db, provider=TemplateProvider())
    draft = gen.generate()
    db.commit()
    assert "\n" in draft.body


def test_parse_output_handles_code_fence():
    text = '```json\n{"topic":"소재","body":"본문\\n두번째줄","hashtags":["a"]}\n```'
    data = parse_output(text)
    topic, body, tags, needs = normalize_draft(data)
    assert topic == "소재"
    assert body == "본문\n두번째줄"
    assert tags == ["a"]
    assert needs is False


def test_parse_output_falls_back_to_plain_text():
    """모델이 JSON 형식을 무시해도 본문을 살려야 한다."""
    data = parse_output("첫 줄 후킹\n\n내용이다 #절약 #꿀팁")
    topic, body, tags, _ = normalize_draft(data)
    assert body.startswith("첫 줄 후킹")
    assert set(tags) == {"절약", "꿀팁"}
    assert "#절약" not in body


def test_parse_output_rejects_empty():
    with pytest.raises(Exception):
        parse_output("")


def test_unknown_provider_raises():
    with pytest.raises(AIProviderError):
        build_provider("does-not-exist")


def test_provider_without_key_reports_unhealthy():
    provider = build_provider("gemini")   # GEMINI_API_KEY 미설정
    ok, msg = provider.health()
    assert ok is False
    assert "GEMINI_API_KEY" in msg


def test_daily_ai_call_limit(db, monkeypatch):
    """무료 쿼터 보호: 하루 호출 상한을 넘으면 생성을 멈춘다."""
    from app.config import settings

    monkeypatch.setattr(settings, "ai_daily_call_limit", 2)

    from app.ai.providers.mock import MockProvider

    provider = MockProvider()
    provider.calls_remote_api = True     # 원격 호출로 간주
    gen = ContentGenerator(db, provider=provider)

    gen.generate()
    gen.generate()
    db.commit()
    with pytest.raises(GenerationError, match="상한"):
        gen.generate()
