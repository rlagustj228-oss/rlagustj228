"""중복 검사 테스트."""
from __future__ import annotations

from app.ai.embeddings import LocalEmbedder, build_embedder
from app.models import ContentItem, ContentStatus
from app.services import dedupe
from app.services.settings_service import set_setting


def _add(db, body: str, status: str = ContentStatus.POSTED) -> ContentItem:
    ch, sh, vec, name = dedupe.fingerprint(body, LocalEmbedder())
    item = ContentItem(
        topic=body[:30], body=body, hashtags=[], status=status,
        content_hash=ch, simhash=sh, embedding=vec, embedding_provider=name,
    )
    db.add(item)
    db.commit()
    return item


BASE = (
    "요즘 다들 이거 모르고 돈 씀.\n\n"
    "1. 안 쓰는 구독 정리\n2. 통신비 점검\n3. 카드 혜택 중복 확인\n\n"
    "이건 진짜 저장해두세요."
)


def test_exact_duplicate_is_detected(db):
    _add(db, BASE)
    result = dedupe.check_duplicate(db, BASE)
    assert result.is_duplicate
    assert result.score == 1.0
    assert "동일한 글" in result.reason


def test_near_duplicate_is_detected(db):
    """문자열이 완전히 같지 않아도 잡아야 한다."""
    _add(db, BASE)
    almost = BASE.replace("이건 진짜 저장해두세요.", "이건 꼭 저장해두세요!!")
    result = dedupe.check_duplicate(db, almost)
    assert result.is_duplicate, result.detail


def test_different_content_is_not_duplicate(db):
    _add(db, BASE)
    other = (
        "월요일 아침이 제일 힘들다.\n\n"
        "커피 한 잔으로 겨우 버틴다.\n알람을 세 번 껐다.\n\n"
        "다들 어떻게 버티는지 궁금하다."
    )
    result = dedupe.check_duplicate(db, other)
    assert not result.is_duplicate
    assert result.score < 0.5


def test_threshold_is_configurable(db):
    _add(db, BASE)
    reworded = "돈 새는 곳 세 가지. 구독 서비스, 통신 요금, 카드 혜택 중복 확인."
    loose = dedupe.check_duplicate(db, reworded, threshold=0.2)
    strict = dedupe.check_duplicate(db, reworded, threshold=0.95)
    assert loose.is_duplicate
    assert not strict.is_duplicate


def test_setting_is_used_as_default_threshold(db):
    _add(db, BASE)
    set_setting(db, "similarity_threshold", 0.05, commit=True)
    result = dedupe.check_duplicate(db, "완전히 다른 이야기지만 구독 이야기도 조금 섞여 있다")
    assert result.is_duplicate  # 기준이 매우 낮으므로 걸린다


def test_cancelled_items_are_not_compared(db):
    """취소/폐기된 글과는 중복 판정하지 않는다."""
    _add(db, BASE, status=ContentStatus.CANCELLED)
    result = dedupe.check_duplicate(db, BASE)
    # content_hash 완전일치는 상태와 무관하게 잡히므로 살짝 바꿔서 확인한다
    tweaked = BASE + "\n한 줄 더."
    result = dedupe.check_duplicate(db, tweaked)
    assert not result.is_duplicate


def test_local_embedder_is_free_and_offline():
    emb = build_embedder("local")
    assert emb.is_paid is False
    vec = emb.embed("테스트 문장")
    assert isinstance(vec, list) and len(vec) == 512


def test_mismatched_embedding_dimension_is_ignored(db):
    """임베딩 방식을 바꾼 뒤에도 비교가 터지지 않아야 한다."""
    item = _add(db, BASE)
    item.embedding = [0.1] * 8       # 차원이 다른 옛 임베딩
    db.commit()
    result = dedupe.check_duplicate(db, "전혀 다른 내용의 글이다. 오늘 날씨가 좋았다.")
    assert not result.is_duplicate
