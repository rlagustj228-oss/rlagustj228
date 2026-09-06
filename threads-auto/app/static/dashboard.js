(function () {
  "use strict";
  const T = window.TA;

  const STAT_DEFS = [
    ["today_posted", "오늘 게시", function (d) { return "한도 " + d.daily_limit + "개"; }],
    ["week_posted", "이번 주 게시", function () { return "월요일 기준"; }],
    ["queued", "대기 중(큐)", function () { return "검사 통과, 예약 전"; }],
    ["scheduled", "예약됨", function (d) {
      return d.next_scheduled_at ? "다음 " + T.fmtDate(d.next_scheduled_at) : "예약 없음";
    }],
    ["needs_review", "승인 대기", function () { return "출처 확인 필요"; }],
    ["failed", "실패", function (d) { return "연속 실패 " + d.consecutive_failures + "회"; }],
  ];

  function renderStats(d) {
    const box = document.getElementById("stats");
    box.innerHTML = "";
    STAT_DEFS.forEach(function (def) {
      box.appendChild(T.el("div", { class: "card stat" }, [
        T.el("div", { class: "label", text: def[1] }),
        T.el("div", { class: "value", text: String(d[def[0]]) }),
        T.el("div", { class: "sub", text: def[2](d) }),
      ]));
    });
  }

  function renderAlert(d) {
    const area = document.getElementById("alert-area");
    area.innerHTML = "";
    if (!d.autopost_enabled) {
      area.appendChild(T.el("div", { class: "card" }, [
        T.el("strong", { class: "err", text: "자동 게시가 꺼져 있다. " }),
        T.el("span", { class: "muted", text: d.stopped_reason || "관리자가 껐거나 아직 켜지 않았다." }),
      ]));
      area.appendChild(T.el("div", { style: "height:12px" }));
    }
  }

  function kv(label, value, cls) {
    return T.el("div", { class: "row", style: "justify-content:space-between" }, [
      T.el("span", { class: "muted", text: label }),
      T.el("span", { class: cls || "", text: String(value) }),
    ]);
  }

  function renderApi(a) {
    const box = document.getElementById("api-status");
    box.innerHTML = "";
    if (!a || !a.user_id) {
      box.appendChild(T.el("div", { class: "err", text: "Threads 계정이 연결되지 않았다." }));
      box.appendChild(T.el("div", { class: "muted", text: "설정 · 연결 페이지에서 연결한다." }));
      return;
    }
    box.appendChild(kv("연결", a.connected ? "정상" : "실패", a.connected ? "ok" : "err"));
    box.appendChild(kv("계정", "@" + (a.username || "-")));
    box.appendChild(kv("user id", a.user_id));
    box.appendChild(kv("토큰 만료", T.fmtDate(a.token_expires_at) +
      (a.token_days_left !== null ? " (" + a.token_days_left + "일 남음)" : ""),
      (a.token_days_left !== null && a.token_days_left < 10) ? "warn" : ""));
    box.appendChild(kv("게시 쿼터(24h)", (a.quota_used || 0) + " / " + (a.quota_total || "?")));
    if (a.auth_failed) {
      box.appendChild(T.el("div", { class: "err", text: "인증 실패: " + a.auth_failed_reason }));
    }
  }

  function renderAi(a) {
    const box = document.getElementById("ai-status");
    box.innerHTML = "";
    box.appendChild(kv("프로바이더", a.provider + " / " + (a.model || "-")));
    box.appendChild(kv("상태", a.healthy ? "정상" : a.message, a.healthy ? "ok" : "err"));
    box.appendChild(kv("임베딩", a.embedding_provider));
    box.appendChild(kv("오늘 AI 호출", a.today_ai_calls + " / " +
      (a.daily_call_limit ? a.daily_call_limit : "무제한")));
    box.appendChild(T.el("div", {
      class: a.is_paid ? "paid-note" : "free-note",
      text: a.cost_warning, style: "margin-top:8px",
    }));
  }

  function renderUpcoming(rows) {
    const tb = document.getElementById("upcoming");
    tb.innerHTML = "";
    if (!rows.length) {
      tb.appendChild(T.el("tr", {}, [T.el("td", { class: "muted", text: "예약된 글이 없다." })]));
      return;
    }
    rows.forEach(function (r) {
      tb.appendChild(T.el("tr", {}, [
        T.el("td", { class: "nowrap", text: T.fmtDate(r.scheduled_at) }),
        T.el("td", {}, [T.badge(r.status)]),
        T.el("td", { text: r.category || "-" }),
        T.el("td", { text: r.preview }),
      ]));
    });
  }

  function renderJobs(rows) {
    const tb = document.getElementById("jobs");
    tb.innerHTML = "";
    if (!rows.length) {
      tb.appendChild(T.el("tr", {}, [T.el("td", { class: "err", text: "스케줄러가 실행 중이 아니다." })]));
      return;
    }
    rows.forEach(function (j) {
      tb.appendChild(T.el("tr", {}, [
        T.el("td", { text: j.name }),
        T.el("td", { class: "nowrap muted", text: T.fmtDate(j.next_run) }),
      ]));
    });
  }

  async function load() {
    const d = await T.api("/api/dashboard");
    renderStats(d); renderAlert(d); renderApi(d.api_status); renderAi(d.ai_status);
    renderJobs(d.scheduler_jobs || []);
    const up = await T.api("/api/system/upcoming?days=3");
    renderUpcoming(up);
  }

  function bind(id, fn) {
    const btn = document.getElementById(id);
    if (btn) { btn.addEventListener("click", function () { T.guard(function () { return fn(btn); }, btn); }); }
  }

  document.addEventListener("DOMContentLoaded", function () {
    T.guard(load);
    setInterval(function () { load().catch(function () {}); }, 30000);

    bind("btn-generate", async function () {
      const r = await T.api("/api/contents/generate", { method: "POST", body: { count: 1 } });
      T.toast(r.message, r.ok ? "ok" : "err");
      await load();
    });
    bind("btn-fill", async function () {
      const r = await T.api("/api/contents/queue/fill", { method: "POST" });
      T.toast(r.message, "ok"); await load();
    });
    bind("btn-plan", async function () {
      const r = await T.api("/api/contents/schedule/plan", { method: "POST" });
      T.toast(r.message, "ok"); await load();
    });
    bind("btn-stop", async function () {
      if (!confirm("자동 게시를 즉시 중단한다. 계속할까?")) { return; }
      const r = await T.api("/api/system/stop", { method: "POST", body: { reason: "관리자 긴급 중지" } });
      T.toast(r.message, "ok"); await load();
    });
    bind("btn-resume", async function () {
      const r = await T.api("/api/system/resume", { method: "POST" });
      T.toast(r.message, "ok"); await load();
    });
    bind("btn-verify", async function () {
      const r = await T.api("/api/threads/verify", { method: "POST" });
      T.toast(r.message, "ok"); await load();
    });
    bind("btn-quota", async function () {
      const r = await T.api("/api/system/check-quota", { method: "POST" });
      T.toast(r.message, "ok"); await load();
    });
    bind("btn-refresh-token", async function () {
      const r = await T.api("/api/threads/refresh-token", { method: "POST" });
      T.toast(r.message, "ok"); await load();
    });
    bind("btn-test-ai", async function () {
      const r = await T.api("/api/system/test-ai", { method: "POST" });
      T.toast(r.message + " — " + (r.detail && r.detail.topic), "ok");
    });
  });
})();
