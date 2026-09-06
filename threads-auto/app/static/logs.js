(function () {
  "use strict";
  const T = window.TA;
  let tab = "posts";

  const VIEWS = {
    posts: {
      url: "/api/logs/posts?limit=120",
      head: ["시각", "글 ID", "동작", "결과", "HTTP", "소요", "게시물 ID", "오류"],
      row: function (r) {
        return [
          T.el("td", { class: "nowrap", text: T.fmtDate(r.request_at) }),
          T.el("td", { text: r.content_id === null ? "-" : String(r.content_id) }),
          T.el("td", { text: r.action }),
          T.el("td", { class: r.success ? "ok" : "err", text: r.success ? "성공" : "실패" }),
          T.el("td", { text: r.http_status === null ? "-" : String(r.http_status) }),
          T.el("td", { class: "nowrap", text: r.duration_ms + "ms" }),
          T.el("td", { text: r.threads_media_id || "-" }),
          T.el("td", { class: "body-cell err",
            text: r.error_message ? "(" + (r.error_code || "") + ") " + r.error_message : "" }),
        ];
      },
    },
    ai: {
      url: "/api/logs/ai?limit=120",
      head: ["시각", "카테고리", "프로바이더", "유료", "결과", "폐기사유", "유사도", "미리보기"],
      row: function (r) {
        return [
          T.el("td", { class: "nowrap", text: T.fmtDate(r.created_at) }),
          T.el("td", { text: r.category || "-" }),
          T.el("td", { text: r.provider + "/" + (r.model || "") }),
          T.el("td", { class: r.is_paid ? "warn" : "ok", text: r.is_paid ? "유료" : "무료" }),
          T.el("td", { class: r.success ? "ok" : "err", text: r.success ? "성공" : "실패" }),
          T.el("td", { text: r.rejected_reason || "-" }),
          T.el("td", { text: r.similarity ? r.similarity.toFixed(2) : "-" }),
          T.el("td", { class: "body-cell muted", text: r.error_message || r.output_preview }),
        ];
      },
    },
    events: {
      url: "/api/logs/events?limit=150",
      head: ["시각", "레벨", "이벤트", "내용"],
      row: function (r) {
        const cls = r.level === "CRITICAL" || r.level === "ERROR" ? "err"
          : (r.level === "WARNING" ? "warn" : "muted");
        return [
          T.el("td", { class: "nowrap", text: T.fmtDate(r.created_at) }),
          T.el("td", { class: cls, text: r.level }),
          T.el("td", { text: r.event }),
          T.el("td", { class: "body-cell",
            text: r.message + (r.detail ? "  " + JSON.stringify(r.detail) : "") }),
        ];
      },
    },
  };

  async function load() {
    const view = VIEWS[tab];
    const rows = await T.api(view.url);
    const head = document.getElementById("log-head");
    head.innerHTML = "";
    head.appendChild(T.el("tr", {}, view.head.map(function (h) {
      return T.el("th", { text: h });
    })));
    const tb = document.getElementById("log-rows");
    tb.innerHTML = "";
    if (!rows.length) {
      tb.appendChild(T.el("tr", {}, [
        T.el("td", { colspan: String(view.head.length), class: "muted", text: "기록이 없다." }),
      ]));
      return;
    }
    rows.forEach(function (r) { tb.appendChild(T.el("tr", {}, view.row(r))); });
  }

  function setTab(name) {
    tab = name;
    ["posts", "ai", "events"].forEach(function (t) {
      document.getElementById("tab-" + t).className =
        "btn-sm" + (t === name ? " btn-primary" : "");
    });
    T.guard(load);
  }

  document.addEventListener("DOMContentLoaded", function () {
    ["posts", "ai", "events"].forEach(function (t) {
      document.getElementById("tab-" + t).addEventListener("click", function () { setTab(t); });
    });
    document.getElementById("btn-reload").addEventListener("click", function () { T.guard(load); });
    setTab("posts");
  });
})();
