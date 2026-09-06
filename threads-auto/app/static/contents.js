(function () {
  "use strict";
  const T = window.TA;
  let page = 1;
  const pageSize = 20;
  let categories = [];

  function closeModal() {
    document.getElementById("modal-root").innerHTML = "";
  }

  function modal(title, bodyNodes, actions) {
    const root = document.getElementById("modal-root");
    root.innerHTML = "";
    const box = T.el("div", { class: "modal-box" }, [T.el("h2", { text: title })].concat(bodyNodes));
    const foot = T.el("div", { class: "row", style: "margin-top:16px;justify-content:flex-end" }, actions);
    box.appendChild(foot);
    const overlay = T.el("div", { class: "modal", onclick: function (e) {
      if (e.target === overlay) { closeModal(); }
    } }, [box]);
    root.appendChild(overlay);
  }

  function categorySelect(selected) {
    const sel = T.el("select", { id: "m-category" }, [T.el("option", { value: "", text: "(카테고리 없음)" })]);
    categories.forEach(function (c) {
      const o = T.el("option", { value: String(c.id), text: c.name });
      if (String(selected) === String(c.id)) { o.setAttribute("selected", "selected"); }
      sel.appendChild(o);
    });
    return sel;
  }

  function openEditor(item) {
    const isNew = !item;
    const body = T.el("textarea", { id: "m-body", style: "min-height:200px" });
    body.value = item ? item.body : "";
    const tags = T.el("input", { id: "m-tags", placeholder: "쉼표로 구분 (예: 절약,꿀팁)" });
    tags.value = item && item.hashtags ? item.hashtags.join(",") : "";
    const link = T.el("input", { id: "m-link", placeholder: "https:// (선택)" });
    link.value = (item && item.link_url) || "";
    const image = T.el("input", { id: "m-image", placeholder: "이미지 URL (공개 URL, 선택)" });
    image.value = (item && item.image_url) || "";
    const counter = T.el("div", { class: "muted", id: "m-count" });

    function updateCount() {
      const tagLen = tags.value.split(",").filter(Boolean).reduce(function (a, t) {
        return a + t.trim().length + 2;
      }, 0);
      const total = body.value.length + tagLen;
      counter.textContent = "본문 " + body.value.length + "자 / 태그 포함 " + total +
        "자 (Threads 상한 500자)";
      counter.className = total > 500 ? "err" : "muted";
    }
    body.addEventListener("input", updateCount);
    tags.addEventListener("input", updateCount);
    setTimeout(updateCount, 0);

    const nodes = [
      T.el("label", { text: "본문" }), body, counter,
      T.el("label", { text: "해시태그" }), tags,
      T.el("label", { text: "카테고리" }), categorySelect(item && item.category_id),
      T.el("label", { text: "링크 첨부 (Threads 는 TEXT 글에만 링크를 붙일 수 있다)" }), link,
      T.el("label", { text: "이미지 URL" }), image,
    ];

    const save = T.el("button", { class: "btn-primary", text: isNew ? "큐에 추가" : "저장" });
    save.addEventListener("click", function () {
      T.guard(async function () {
        const payload = {
          body: body.value.trim(),
          hashtags: tags.value.split(",").map(function (s) { return s.trim(); }).filter(Boolean),
          category_id: document.getElementById("m-category").value
            ? Number(document.getElementById("m-category").value) : null,
          link_url: link.value.trim() || null,
          image_url: image.value.trim() || null,
        };
        if (isNew) {
          await T.api("/api/contents", { method: "POST", body: payload });
          T.toast("큐에 추가했다.", "ok");
        } else {
          await T.api("/api/contents/" + item.id, { method: "PATCH", body: payload });
          T.toast("저장했다.", "ok");
        }
        closeModal();
        await load();
      }, save);
    });

    modal(isNew ? "직접 작성" : "글 수정 #" + item.id, nodes, [
      T.el("button", { text: "닫기", onclick: closeModal }), save,
    ]);
  }

  function openReplace(item) {
    const body = T.el("textarea", { style: "min-height:200px" });
    body.value = item.body;
    const note = T.el("div", { class: "paid-note" }, [
      "Threads 공식 API 에는 게시물 수정 기능이 없다. " +
      "이 작업은 기존 게시물을 삭제하고 새 내용으로 다시 올린다. " +
      "좋아요와 댓글은 사라지고, 삭제는 24시간당 100회로 제한된다.",
    ]);
    const go = T.el("button", { class: "btn-danger", text: "삭제 후 재게시" });
    go.addEventListener("click", function () {
      T.guard(async function () {
        const r = await T.api("/api/contents/" + item.id + "/replace", {
          method: "POST", body: { body: body.value.trim() },
        });
        T.toast(r.message, "ok"); closeModal(); await load();
      }, go);
    });
    modal("게시물 교체 #" + item.id, [note, T.el("label", { text: "새 본문" }), body], [
      T.el("button", { text: "닫기", onclick: closeModal }), go,
    ]);
  }

  function openSchedule(item) {
    const input = T.el("input", { type: "datetime-local" });
    const d = new Date(Date.now() + 60 * 60 * 1000);
    const p = function (n) { return String(n).padStart(2, "0"); };
    input.value = d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) +
      "T" + p(d.getHours()) + ":" + p(d.getMinutes());
    const go = T.el("button", { class: "btn-primary", text: "예약" });
    go.addEventListener("click", function () {
      T.guard(async function () {
        if (!input.value) { throw new Error("시각을 선택한다."); }
        await T.api("/api/contents/" + item.id + "/schedule", {
          method: "POST", body: { scheduled_at: input.value },
        });
        T.toast("예약했다.", "ok"); closeModal(); await load();
      }, go);
    });
    modal("예약 등록 #" + item.id, [T.el("label", { text: "게시 시각" }), input], [
      T.el("button", { text: "닫기", onclick: closeModal }), go,
    ]);
  }

  function action(label, cls, fn) {
    const b = T.el("button", { class: "btn-sm " + (cls || ""), text: label });
    b.addEventListener("click", function () { T.guard(function () { return fn(b); }, b); });
    return b;
  }

  function rowActions(item) {
    const acts = [];
    const posted = item.status === "POSTED";

    if (!posted && item.status !== "POSTING") {
      acts.push(action("수정", "", function () { openEditor(item); }));
    }
    if (item.status === "NEEDS_REVIEW") {
      acts.push(action("승인", "btn-ok", async function () {
        await T.api("/api/contents/" + item.id + "/approve", { method: "POST" });
        T.toast("승인했다.", "ok"); await load();
      }));
    }
    if (!posted && ["QUEUED", "SCHEDULED", "NEEDS_REVIEW", "FAILED", "DRAFT"].indexOf(item.status) >= 0) {
      acts.push(action("예약", "", function () { openSchedule(item); }));
      acts.push(action("즉시 게시", "btn-primary", async function () {
        if (!confirm("지금 바로 Threads 에 올린다. 계속할까?")) { return; }
        const r = await T.api("/api/contents/" + item.id + "/publish", { method: "POST" });
        T.toast(r.message, "ok"); await load();
      }));
    }
    if (item.status === "SCHEDULED") {
      acts.push(action("예약 취소", "", async function () {
        await T.api("/api/contents/" + item.id + "/cancel", { method: "POST" });
        T.toast("취소했다.", "ok"); await load();
      }));
    }
    if (["CANCELLED", "FAILED", "REJECTED"].indexOf(item.status) >= 0) {
      acts.push(action("큐로 복귀", "", async function () {
        await T.api("/api/contents/" + item.id + "/requeue", { method: "POST" });
        T.toast("큐로 되돌렸다.", "ok"); await load();
      }));
    }
    if (!posted) {
      acts.push(action("재생성", "", async function () {
        const r = await T.api("/api/contents/" + item.id + "/regenerate", { method: "POST" });
        T.toast(r.message, "ok"); await load();
      }));
    }
    if (posted && !item.deleted_on_threads) {
      acts.push(action("교체", "", function () { openReplace(item); }));
      acts.push(action("Threads 삭제", "btn-danger", async function () {
        if (!confirm("Threads 에서 이 게시물을 삭제한다. 되돌릴 수 없다.")) { return; }
        const r = await T.api("/api/contents/" + item.id + "/threads", { method: "DELETE" });
        T.toast(r.message, "ok"); await load();
      }));
    }
    acts.push(action("DB 삭제", "btn-danger", async function () {
      if (!confirm("DB 기록을 삭제한다. 계속할까?")) { return; }
      const r = await T.api("/api/contents/" + item.id, { method: "DELETE" });
      T.toast(r.message, "ok"); await load();
    }));
    return acts;
  }

  function render(data) {
    const tb = document.getElementById("rows");
    tb.innerHTML = "";
    document.getElementById("count-label").textContent = "총 " + data.total + "건";
    document.getElementById("page-label").textContent =
      data.page + " / " + Math.max(1, Math.ceil(data.total / data.page_size));

    if (!data.items.length) {
      tb.appendChild(T.el("tr", {}, [T.el("td", { colspan: "7", class: "muted", text: "결과가 없다." })]));
      return;
    }
    data.items.forEach(function (item) {
      const timeCell = item.posted_at
        ? T.el("td", { class: "nowrap" }, [
            T.el("div", { class: "ok", text: T.fmtDate(item.posted_at) }),
            item.permalink
              ? T.el("a", { href: item.permalink, target: "_blank", rel: "noopener", text: "게시물 보기" })
              : T.el("span", {}),
          ])
        : T.el("td", { class: "nowrap muted", text: T.fmtDate(item.scheduled_at) });

      const bodyCell = T.el("td", { class: "body-cell" }, [
        T.el("div", { text: item.body }),
        item.hashtags && item.hashtags.length
          ? T.el("div", { class: "muted", text: item.hashtags.map(function (t) { return "#" + t; }).join(" ") })
          : T.el("span", {}),
        item.status_reason
          ? T.el("div", { class: "muted", style: "font-size:11px", text: "· " + item.status_reason })
          : T.el("span", {}),
        item.last_error_message
          ? T.el("div", { class: "err", style: "font-size:11px",
              text: "오류(" + (item.last_error_code || "") + "): " + item.last_error_message })
          : T.el("span", {}),
      ]);

      tb.appendChild(T.el("tr", {}, [
        T.el("td", { text: String(item.id) }),
        T.el("td", {}, [T.badge(item.status)]),
        T.el("td", { text: item.category_name || "-" }),
        bodyCell,
        timeCell,
        T.el("td", { text: item.quality_score ? String(item.quality_score) : "-" }),
        T.el("td", { class: "row" }, rowActions(item)),
      ]));
    });
  }

  async function load() {
    const params = new URLSearchParams();
    const st = document.getElementById("f-status").value;
    const cat = document.getElementById("f-category").value;
    const q = document.getElementById("f-q").value.trim();
    if (st) { params.set("status", st); }
    if (cat) { params.set("category_id", cat); }
    if (q) { params.set("q", q); }
    params.set("page", String(page));
    params.set("page_size", String(pageSize));
    const data = await T.api("/api/contents?" + params.toString());
    render(data);
  }

  document.addEventListener("DOMContentLoaded", function () {
    T.guard(async function () {
      categories = await T.api("/api/categories");
      const sel = document.getElementById("f-category");
      categories.forEach(function (c) {
        sel.appendChild(T.el("option", { value: String(c.id), text: c.name }));
      });
      await load();
    });

    document.getElementById("btn-search").addEventListener("click", function () {
      page = 1; T.guard(load);
    });
    document.getElementById("f-status").addEventListener("change", function () { page = 1; T.guard(load); });
    document.getElementById("f-category").addEventListener("change", function () { page = 1; T.guard(load); });
    document.getElementById("prev").addEventListener("click", function () {
      if (page > 1) { page -= 1; T.guard(load); }
    });
    document.getElementById("next").addEventListener("click", function () { page += 1; T.guard(load); });
    document.getElementById("btn-new").addEventListener("click", function () { openEditor(null); });

    const gen = document.getElementById("btn-gen");
    gen.addEventListener("click", function () {
      T.guard(async function () {
        const n = Number(prompt("몇 개를 생성할까?", "3") || 0);
        if (!n) { return; }
        const r = await T.api("/api/contents/generate", { method: "POST", body: { count: n } });
        T.toast(r.message, r.ok ? "ok" : "err");
        await load();
      }, gen);
    });
  });
})();
