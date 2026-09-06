"""파이프라인(금칙어 → 중복 → 품질 → 큐) 테스트."""
from __future__ import annotations

from app.ai.providers.mock import MockProvider
from app.models import BannedWord, Category, ContentItem, ContentStatus
from app.services import pipeline, quality
from app.services.settings_service import set_setting

GOOD = (
    "요즘 다들 이거 모르고 돈 씀.\n\n"
    "1. 안 쓰는 구독 서비스부터 정리한다\n"
    "2. 통신 요금제를 한 번 점검한다\n"
    "3. 카드 혜택이 겹치는지 확인한다\n\n"
    "전부 다 할 필요는 없다. 하나만 골라도 된다.\n"
    "다들 어떻게 하고 있는지 궁금하다."
)


def _plain_category(db) -> Category:
    """출처 확인이 필요 없는 카테고리. 상태를 단정적으로 검증할 때 쓴다."""
    return (
        db.query(Category)
        .filter(Category.requires_source_check.is_(False), Category.is_active.is_(True))
        .first()
    )


def _generator(db, texts):
    from app.ai.generator import ContentGenerator

    return ContentGenerator(db, provider=MockProvider(texts=texts))


def test_pipeline_queues_good_content(db):
    result = pipeline.run_once(
        db, category=_plain_category(db), generator=_generator(db, [GOOD])
    )
    assert result.ok, result.reason
    assert result.content.status == ContentStatus.QUEUED
    assert result.quality_score >= 60


def test_banned_word_blocks_content(db):
    db.add(BannedWord(word="테스트금칙어", severity="block"))
    db.commit()
    bad = GOOD.replace("1. 안 쓰는 구독 서비스부터 정리한다", "1. 테스트금칙어 상품에 넣는다")
    result = pipeline.run_once(db, generator=_generator(db, [bad]), max_attempts=1)
    assert not result.ok
    assert result.stage == "금칙어 검사"
    item = db.query(ContentItem).first()
    assert item.status == ContentStatus.REJECTED
    assert "테스트금칙어" in item.status_reason


def test_pii_is_scrubbed_not_rejected(db):
    """개인정보는 글을 버리지 않고 자동 제거한다."""
    with_pii = GOOD + "\n문의는 010-1234-5678 로 주세요."
    result = pipeline.run_once(
        db, category=_plain_category(db), generator=_generator(db, [with_pii]), max_attempts=1
    )
    assert result.ok
    assert "010-1234-5678" not in result.content.body
    assert "[연락처 삭제]" in result.content.body


def test_low_quality_is_rejected(db):
    result = pipeline.run_once(db, generator=_generator(db, ["짧음"]), max_attempts=1)
    assert not result.ok
    assert result.stage == "품질 검사"
    assert db.query(ContentItem).first().status == ContentStatus.REJECTED


def test_duplicate_is_rejected_then_retried(db):
    """첫 시도가 중복이면 폐기하고 다시 만든다."""
    cat = _plain_category(db)
    pipeline.run_once(db, category=cat, generator=_generator(db, [GOOD]))
    other = (
        "월요일 아침은 늘 버겁다.\n\n"
        "알람을 세 번은 끈다.\n출근길 커피 한 잔으로 겨우 산다.\n"
        "그래도 점심시간만 보고 버틴다.\n\n"
        "다들 월요일 어떻게 버티는지 궁금하다."
    )
    result = pipeline.run_once(
        db, category=cat, generator=_generator(db, [GOOD, other]), max_attempts=2
    )
    assert result.ok
    assert result.attempts == 2
    rejected = db.query(ContentItem).filter(ContentItem.status == ContentStatus.REJECTED).all()
    assert len(rejected) == 1


def test_source_check_category_goes_to_review(db):
    """뉴스/연예처럼 출처 확인이 필요한 카테고리는 자동 게시하지 않는다."""
    cat = Category(name="테스트뉴스", requires_source_check=True, topic_seeds="이슈")
    db.add(cat)
    db.commit()
    result = pipeline.run_once(db, category=cat, generator=_generator(db, [GOOD]), max_attempts=1)
    assert result.ok
    assert result.content.status == ContentStatus.NEEDS_REVIEW


def test_unverified_claim_marker_triggers_review(db):
    """'단독', '밝혀졌다' 같은 표현이 있으면 사람이 확인하도록 돌린다."""
    risky = GOOD.replace("요즘 다들 이거 모르고 돈 씀.", "단독 보도로 밝혀졌다.")
    result = pipeline.run_once(
        db, category=_plain_category(db), generator=_generator(db, [risky]), max_attempts=1
    )
    assert result.ok
    assert result.content.status == ContentStatus.NEEDS_REVIEW


def test_topic_cooldown_blocks_same_topic(db):
    cat = _plain_category(db)
    first = pipeline.run_once(db, category=cat, generator=_generator(db, [GOOD]))
    assert first.ok
    # 같은 소재(topic)를 다시 만들면 걸러진다
    result = pipeline.run_once(db, category=cat, generator=_generator(db, [GOOD]), max_attempts=1)
    assert not result.ok
    assert result.stage == "중복 검사"


def test_fill_queue_respects_target(db):
    set_setting(db, "queue_target_size", 3, commit=True)
    stats = pipeline.fill_queue(db, target=3, max_new=10)
    assert stats["target"] == 3
    queued = db.query(ContentItem).filter(
        ContentItem.status.in_([ContentStatus.QUEUED, ContentStatus.NEEDS_REVIEW])
    ).count()
    assert queued >= 1


def test_quality_flags_ai_smell():
    r = quality.evaluate(
        "오늘은 절약에 대해 알아보겠습니다.\n\n결론적으로 여러분 모두에게 도움이 될 것입니다.\n"
        "본 글에서는 다음과 같습니다.\n요약하자면 이렇습니다.\n정리하자면 그렇습니다."
    )
    assert not r.ok
    assert any("AI 표현" in i for i in r.issues)


def test_quality_rejects_over_500_chars():
    r = quality.evaluate("가" * 490 + "\n다들 어떻게 생각할까?", ["태그하나", "태그둘", "태그셋"])
    assert not r.ok
    assert any("500자" in i for i in r.issues)
