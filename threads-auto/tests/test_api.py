"""관리자 API 통합 테스트 (로그인, CSRF, 콘텐츠, 설정)."""
from __future__ import annotations

from datetime import timedelta

from app.models import ContentItem, ContentStatus
from app.utils.timeutil import now


def test_login_success_sets_cookies(client):
    res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "test-password-1234"}
    )
    assert res.status_code == 200
    assert res.json()["username"] == "admin"
    assert "ta_session" in res.cookies or "ta_session" in client.cookies
    assert res.json()["csrf_token"]


def test_login_wrong_password(client):
    res = client.post("/api/auth/login", json={"username": "admin", "password": "nope"})
    assert res.status_code == 401
    assert "올바르지 않다" in res.json()["detail"]


def test_login_unknown_user_gives_same_message(client):
    res = client.post("/api/auth/login", json={"username": "ghost", "password": "nope"})
    assert res.status_code == 401
    assert "올바르지 않다" in res.json()["detail"]


def test_protected_api_requires_login(client):
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/contents").status_code == 401


def test_pages_redirect_to_login_when_anonymous(client):
    res = client.get("/", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["location"].endswith("/login")


def test_healthz_is_public(client):
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json()["db"] is True


def test_csrf_required_for_mutations(auth_client):
    headers = {"X-CSRF-Token": ""}
    res = auth_client.post("/api/contents/generate", json={"count": 1}, headers=headers)
    assert res.status_code == 403
    assert "CSRF" in res.json()["detail"]


def test_generate_and_list_contents(auth_client):
    res = auth_client.post("/api/contents/generate", json={"count": 2})
    assert res.status_code == 200, res.text
    assert res.json()["ok"]

    listed = auth_client.get("/api/contents").json()
    assert listed["total"] >= 1
    assert listed["items"][0]["body"]


def test_create_content_manually(auth_client):
    body = (
        "요즘 이거 모르면 손해다.\n\n"
        "1. 안 쓰는 구독을 정리한다\n2. 통신 요금제를 점검한다\n\n"
        "다들 어떻게 하고 있는지 궁금하다."
    )
    res = auth_client.post("/api/contents", json={"body": body, "hashtags": ["절약"]})
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["status"] in (ContentStatus.QUEUED, ContentStatus.NEEDS_REVIEW)
    assert data["hashtags"] == ["절약"]


def test_duplicate_manual_content_is_rejected(auth_client):
    body = (
        "이건 진짜 저장해두면 좋다.\n\n"
        "1. 첫 번째 항목을 챙긴다\n2. 두 번째 항목도 챙긴다\n\n"
        "혹시 더 좋은 방법 있으면 알려달라."
    )
    assert auth_client.post("/api/contents", json={"body": body}).status_code == 201
    res = auth_client.post("/api/contents", json={"body": body})
    assert res.status_code == 409
    assert "중복" in res.json()["detail"]


def test_schedule_and_cancel_via_api(auth_client, db):
    item = ContentItem(topic="t", body="본문", status=ContentStatus.QUEUED)
    db.add(item)
    db.commit()

    when = (now() + timedelta(hours=2)).isoformat()
    res = auth_client.post(f"/api/contents/{item.id}/schedule", json={"scheduled_at": when})
    assert res.status_code == 200
    assert res.json()["status"] == ContentStatus.SCHEDULED

    res = auth_client.post(f"/api/contents/{item.id}/cancel")
    assert res.status_code == 200
    assert res.json()["status"] == ContentStatus.CANCELLED


def test_cannot_edit_posted_content(auth_client, db):
    item = ContentItem(topic="t", body="본문", status=ContentStatus.POSTED, threads_media_id="1")
    db.add(item)
    db.commit()
    res = auth_client.patch(f"/api/contents/{item.id}", json={"body": "새 본문"})
    assert res.status_code == 400
    assert "수정" in res.json()["detail"]


def test_approve_needs_review(auth_client, db):
    item = ContentItem(topic="t", body="본문", status=ContentStatus.NEEDS_REVIEW)
    db.add(item)
    db.commit()
    res = auth_client.post(f"/api/contents/{item.id}/approve")
    assert res.status_code == 200
    assert res.json()["status"] == ContentStatus.QUEUED


def test_publish_without_account_returns_error(auth_client, db):
    item = ContentItem(topic="t", body="본문", status=ContentStatus.QUEUED)
    db.add(item)
    db.commit()
    res = auth_client.post(f"/api/contents/{item.id}/publish")
    assert res.status_code == 400
    assert "계정" in res.json()["detail"]


def test_category_crud(auth_client):
    res = auth_client.post("/api/categories", json={"name": "새카테고리", "weight": 5})
    assert res.status_code == 201
    cid = res.json()["id"]

    dup = auth_client.post("/api/categories", json={"name": "새카테고리"})
    assert dup.status_code == 409

    res = auth_client.patch(f"/api/categories/{cid}", json={"weight": 20, "daily_limit": 2})
    assert res.json()["weight"] == 20
    assert res.json()["daily_limit"] == 2

    assert auth_client.delete(f"/api/categories/{cid}").status_code == 200
    names = [c["name"] for c in auth_client.get("/api/categories").json()]
    assert "새카테고리" not in names


def test_banned_word_crud(auth_client):
    res = auth_client.post("/api/banned-words", json={"word": "테스트차단어"})
    assert res.status_code == 201
    wid = res.json()["id"]
    assert auth_client.delete(f"/api/banned-words/{wid}").status_code == 200


def test_prompt_update_requires_placeholders(auth_client):
    bad = auth_client.put(
        "/api/prompt", json={"system_prompt": "시스템 프롬프트를 충분히 길게 적는다.", "user_prompt": "자리표시자가 하나도 들어 있지 않은 프롬프트다."}
    )
    assert bad.status_code == 400
    assert "자리표시자" in bad.json()["detail"]

    good = auth_client.put(
        "/api/prompt",
        json={
            "system_prompt": "시스템 프롬프트를 이렇게 바꾼다.",
            "user_prompt": "{category} {category_hint} {format_name} {format_guide} "
                           "{topic_seed} {recent_topics}",
        },
    )
    assert good.status_code == 200
    assert auth_client.post("/api/prompt/reset").status_code == 200


def test_settings_roundtrip(auth_client):
    res = auth_client.put(
        "/api/settings",
        json={"daily_post_limit": 7, "schedule_mode": "random", "min_interval_minutes": 90},
    )
    assert res.status_code == 200
    values = auth_client.get("/api/settings").json()["values"]
    assert values["daily_post_limit"] == 7
    assert values["schedule_mode"] == "random"
    assert values["min_interval_minutes"] == 90


def test_settings_reject_bad_mode(auth_client):
    res = auth_client.put("/api/settings", json={"schedule_mode": "weird"})
    assert res.status_code == 422


def test_emergency_stop_and_resume(auth_client):
    res = auth_client.post("/api/system/stop", json={"reason": "테스트 중지"})
    assert res.status_code == 200
    assert auth_client.get("/api/dashboard").json()["autopost_enabled"] is False

    assert auth_client.post("/api/system/resume").status_code == 200
    assert auth_client.get("/api/dashboard").json()["autopost_enabled"] is True


def test_dashboard_reports_free_ai_config(auth_client):
    ai = auth_client.get("/api/dashboard").json()["ai_status"]
    assert ai["is_paid"] is False
    assert "무료" in ai["cost_warning"]


def test_logs_endpoints(auth_client):
    auth_client.post("/api/contents/generate", json={"count": 1})
    assert isinstance(auth_client.get("/api/logs/ai").json(), list)
    assert isinstance(auth_client.get("/api/logs/posts").json(), list)
    assert isinstance(auth_client.get("/api/logs/events").json(), list)


def test_logout_clears_session(auth_client):
    assert auth_client.post("/api/auth/logout").status_code == 200
    assert auth_client.get("/api/dashboard").status_code == 401


def test_security_headers_present(client):
    res = client.get("/login")
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy" in res.headers


def test_sql_injection_attempt_is_parameterized(auth_client):
    res = auth_client.get("/api/contents", params={"q": "'; DROP TABLE content_items; --"})
    assert res.status_code == 200
    # 테이블이 살아 있어야 한다
    assert auth_client.get("/api/contents").status_code == 200
