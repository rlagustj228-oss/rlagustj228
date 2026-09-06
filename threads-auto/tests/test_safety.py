"""안전장치 / 개인정보 / 금칙어 / 서킷브레이커 단위 테스트."""
from __future__ import annotations

from app.models import BannedWord
from app.services import moderation
from app.services.settings_service import (
    emergency_stop,
    get_setting,
    register_failure,
    reset_failures,
    resume_autopost,
)
from app.utils import pii


def test_pii_patterns():
    text = (
        "연락처 010-1234-5678, 이메일 me@example.com, "
        "주민번호 900101-1234567, 카드 1234-5678-9012-3456"
    )
    scrubbed, found = pii.scrub(text)
    assert set(found) >= {"phone", "email", "rrn", "card"}
    assert "010-1234-5678" not in scrubbed
    assert "me@example.com" not in scrubbed
    assert "900101-1234567" not in scrubbed
    assert "1234-5678-9012-3456" not in scrubbed


def test_clean_text_has_no_pii():
    assert pii.contains_pii("오늘 날씨가 좋았다. 산책하기 딱 좋은 날.") is False


def test_moderation_blocks_banned_word(db):
    db.add(BannedWord(word="차단단어", severity="block"))
    db.commit()
    result = moderation.check(db, "이 글에는 차단단어 가 들어 있다")
    assert result.ok is False
    assert "차단단어" in result.blocked_words


def test_moderation_warns_but_allows(db):
    db.add(BannedWord(word="주의단어", severity="warn"))
    db.commit()
    result = moderation.check(db, "이 글에는 주의단어 가 들어 있다")
    assert result.ok is True
    assert "주의단어" in result.warned_words


def test_unverified_claim_requires_fact_check(db):
    result = moderation.check(db, "단독으로 밝혀졌다. 오늘 확인됐다.")
    assert result.needs_fact_check is True


def test_risky_assertion_requires_fact_check(db):
    result = moderation.check(db, "이 방법은 무조건 된다. 100% 보장한다.")
    assert result.needs_fact_check is True


def test_normal_text_needs_no_fact_check(db):
    result = moderation.check(db, "냉장고를 정리하면 식재료 낭비가 줄어든다.")
    assert result.needs_fact_check is False
    assert result.ok is True


def test_source_check_category_forces_fact_check(db):
    result = moderation.check(db, "평범한 문장이다.", requires_source_check=True)
    assert result.needs_fact_check is True


def test_circuit_breaker_trips_at_threshold(db):
    from app.services.settings_service import set_setting

    set_setting(db, "max_consecutive_failures", 3, commit=True)
    assert register_failure(db, "1") == 1
    assert get_setting(db, "autopost_enabled") is True
    assert register_failure(db, "2") == 2
    assert get_setting(db, "autopost_enabled") is True
    assert register_failure(db, "3") == 3
    assert get_setting(db, "autopost_enabled") is False


def test_reset_failures(db):
    register_failure(db, "x")
    reset_failures(db)
    assert int(get_setting(db, "consecutive_failures")) == 0


def test_emergency_stop_and_resume(db):
    emergency_stop(db, "테스트 사유")
    assert get_setting(db, "autopost_enabled") is False
    assert "테스트 사유" in str(get_setting(db, "stopped_reason"))

    resume_autopost(db)
    assert get_setting(db, "autopost_enabled") is True
    assert get_setting(db, "stopped_reason") == ""
    assert int(get_setting(db, "consecutive_failures")) == 0


def test_setting_zero_is_preserved(db):
    """0 을 '값 없음'으로 오해하면 재시도 설정이 무력화된다."""
    from app.services.settings_service import set_setting

    set_setting(db, "max_publish_retries", 0, commit=True)
    assert get_setting(db, "max_publish_retries") == 0
