(function () {
  "use strict";
  const T = window.TA;

  const FIELDS = [
    ["s-autopost", "autopost_enabled", "bool"],
    ["s-autogen", "auto_generate_enabled", "bool"],
    ["s-daily", "daily_post_limit", "int"],
    ["s-gap", "min_interval_minutes", "int"],
    ["s-mode", "schedule_mode", "str"],
    ["s-times", "fixed_post_times", "str"],
    ["s-start", "post_window_start", "str"],
    ["s-end", "post_window_end", "str"],
    ["s-qtarget", "queue_target_size", "int"],
    ["s-qmin", "queue_min_size", "int"],
    ["s-maxfail", "max_consecutive_failures", "int"],
    ["s-retry", "max_publish_retries", "int"],
    ["s-sim", "similarity_threshold", "float"],
    ["s-ai", "ai_provider", "str"],
    ["s-emb", "embedding_provider", "str"],
  ];

  function costNote() {
    const ai = document.getElementById("s-ai").value;
    const emb = document.getElementById("s-emb").value;
    const paid = ai === "openai" || emb === "openai";
    const box = document.getElementById("cost-note");
    box.className = paid ? "paid-note" : "free-note";
    box.textContent = paid
      ? "유료 API 가 선택돼 있다. OpenAI 호출량만큼 요금이 발생한다."
      : "현재 구성은 요금이 발생하지 않는다(무료 티어 또는 로컬 계산).";
  }

  async function load() {
    const s = (await T.api("/api/settings")).values;
    FIELDS.forEach(function (f) {
      const el = document.getElementById(f[0]);
      if (!el) { return; }
      if (f[2] === "bool") { el.checked = Boolean(s[f[1]]); }
      else { el.value = s[f[1]] === null || s[f[1]] === undefined ? "" : String(s[f[1]]); }
    });
    costNote();

    const d = await T.api("/api/dashboard");
    const a = d.api_status || {};
    const box = document.getElementById("conn-info");
    box.innerHTML = "";
    if (!a.user_id) {
      box.appendChild(T.el("div", { class: "err", text: "연결된 계정이 없다." }));
      box.appendChild(T.el("div", { class: "muted",
        text: ".env 의 THREADS_APP_ID / THREADS_APP_SECRET 를 채운 뒤 아래 버튼으로 연결한다." }));
    } else {
      box.appendChild(T.el("div", {
        class: a.connected ? "ok" : "err",
        text: (a.connected ? "연결됨" : "인증 실패") + " · @" + (a.username || "-") + " (id " + a.user_id + ")",
      }));
      box.appendChild(T.el("div", { class: "muted",
        text: "토큰 만료 " + T.fmtDate(a.token_expires_at) +
          (a.token_days_left !== null ? " · " + a.token_days_left + "일 남음" : "") }));
      box.appendChild(T.el("div", { class: "muted",
        text: "24시간 게시 쿼터 " + (a.quota_used || 0) + " / " + (a.quota_total || "?") }));
      if (a.auth_failed) {
        box.appendChild(T.el("div", { class: "err", text: a.auth_failed_reason }));
      }
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const params = new URLSearchParams(window.location.search);
    const msg = document.getElementById("oauth-msg");
    if (params.get("oauth_ok")) {
      msg.appendChild(T.el("div", { class: "card ok", text: "Threads 계정을 연결했다." }));
    } else if (params.get("oauth_error")) {
      msg.appendChild(T.el("div", { class: "card err", text: "연결 실패: " + params.get("oauth_error") }));
    }

    T.guard(load);
    document.getElementById("s-ai").addEventListener("change", costNote);
    document.getElementById("s-emb").addEventListener("change", costNote);

    const save = document.getElementById("btn-save");
    save.addEventListener("click", function () {
      T.guard(async function () {
        const body = {};
        FIELDS.forEach(function (f) {
          const el = document.getElementById(f[0]);
          if (!el) { return; }
          if (f[2] === "bool") { body[f[1]] = el.checked; }
          else if (f[2] === "int") { body[f[1]] = Number(el.value || 0); }
          else if (f[2] === "float") { body[f[1]] = Number(el.value || 0); }
          else { body[f[1]] = el.value; }
        });
        const r = await T.api("/api/settings", { method: "PUT", body: body });
        T.toast(r.message, "ok");
        await load();
      }, save);
    });

    function bind(id, path, confirmText) {
      const btn = document.getElementById(id);
      btn.addEventListener("click", function () {
        T.guard(async function () {
          if (confirmText && !confirm(confirmText)) { return; }
          const r = await T.api(path, { method: "POST" });
          T.toast(r.message, "ok");
          await load();
        }, btn);
      });
    }
    bind("btn-verify", "/api/threads/verify");
    bind("btn-refresh", "/api/threads/refresh-token");
    bind("btn-disconnect", "/api/threads/disconnect", "연결을 해제하면 자동 게시도 꺼진다. 계속할까?");
  });
})();
