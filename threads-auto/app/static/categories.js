(function () {
  "use strict";
  const T = window.TA;

  function num(v) { return v === "" || v === null ? 0 : Number(v); }

  async function patch(id, payload) {
    await T.api("/api/categories/" + id, { method: "PATCH", body: payload });
    T.toast("저장했다.", "ok");
  }

  function renderCats(rows) {
    const tb = document.getElementById("cat-rows");
    tb.innerHTML = "";
    rows.forEach(function (c) {
      const name = T.el("input", { value: c.name });
      const weight = T.el("input", { type: "number", value: String(c.weight), min: "1", max: "100" });
      const limit = T.el("input", { type: "number", value: String(c.daily_limit), min: "0" });
      const src = T.el("input", { type: "checkbox" });
      src.checked = c.requires_source_check;
      const act = T.el("input", { type: "checkbox" });
      act.checked = c.is_active;
      const seeds = T.el("input", { value: c.topic_seeds || "" });

      const save = T.el("button", { class: "btn-sm btn-primary", text: "저장" });
      save.addEventListener("click", function () {
        T.guard(async function () {
          await patch(c.id, {
            name: name.value.trim(), weight: num(weight.value),
            daily_limit: num(limit.value), requires_source_check: src.checked,
            is_active: act.checked, topic_seeds: seeds.value,
          });
        }, save);
      });
      const del = T.el("button", { class: "btn-sm btn-danger", text: "삭제" });
      del.addEventListener("click", function () {
        T.guard(async function () {
          if (!confirm("'" + c.name + "' 카테고리를 삭제한다.")) { return; }
          const r = await T.api("/api/categories/" + c.id, { method: "DELETE" });
          T.toast(r.message, "ok"); await load();
        }, del);
      });

      tb.appendChild(T.el("tr", {}, [
        T.el("td", {}, [name]), T.el("td", {}, [weight]), T.el("td", {}, [limit]),
        T.el("td", { style: "text-align:center" }, [src]),
        T.el("td", { style: "text-align:center" }, [act]),
        T.el("td", {}, [seeds]),
        T.el("td", { class: "row" }, [save, del]),
      ]));
    });
  }

  function renderWords(rows) {
    const box = document.getElementById("word-list");
    box.innerHTML = "";
    if (!rows.length) { box.appendChild(T.el("span", { class: "muted", text: "등록된 금칙어가 없다." })); }
    rows.forEach(function (w) {
      const chip = T.el("span", { class: "pill" }, [
        w.word + (w.severity === "warn" ? " (주의)" : ""),
      ]);
      const x = T.el("button", { class: "btn-sm", text: "×", style: "margin-left:6px;padding:0 6px" });
      x.addEventListener("click", function () {
        T.guard(async function () {
          await T.api("/api/banned-words/" + w.id, { method: "DELETE" });
          await load();
        }, x);
      });
      chip.appendChild(x);
      box.appendChild(chip);
    });
  }

  async function load() {
    renderCats(await T.api("/api/categories"));
    renderWords(await T.api("/api/banned-words"));
    const p = await T.api("/api/prompt");
    document.getElementById("p-system").value = p.system_prompt;
    document.getElementById("p-user").value = p.user_prompt;
  }

  document.addEventListener("DOMContentLoaded", function () {
    T.guard(load);

    const addCat = document.getElementById("btn-add-cat");
    addCat.addEventListener("click", function () {
      T.guard(async function () {
        const name = document.getElementById("nc-name").value.trim();
        if (!name) { throw new Error("이름을 입력한다."); }
        await T.api("/api/categories", { method: "POST", body: {
          name: name,
          description: document.getElementById("nc-desc").value.trim(),
          prompt_hint: document.getElementById("nc-hint").value.trim(),
          topic_seeds: document.getElementById("nc-seeds").value.trim(),
          weight: num(document.getElementById("nc-weight").value) || 10,
          daily_limit: num(document.getElementById("nc-limit").value),
          requires_source_check: document.getElementById("nc-source").checked,
        } });
        T.toast("추가했다.", "ok");
        document.getElementById("nc-name").value = "";
        await load();
      }, addCat);
    });

    const addWord = document.getElementById("btn-add-word");
    addWord.addEventListener("click", function () {
      T.guard(async function () {
        const word = document.getElementById("nw-word").value.trim();
        if (!word) { throw new Error("단어를 입력한다."); }
        await T.api("/api/banned-words", { method: "POST", body: {
          word: word, severity: document.getElementById("nw-sev").value,
        } });
        document.getElementById("nw-word").value = "";
        await load();
      }, addWord);
    });

    const savePrompt = document.getElementById("btn-save-prompt");
    savePrompt.addEventListener("click", function () {
      T.guard(async function () {
        await T.api("/api/prompt", { method: "PUT", body: {
          system_prompt: document.getElementById("p-system").value,
          user_prompt: document.getElementById("p-user").value,
        } });
        T.toast("프롬프트를 저장했다.", "ok");
      }, savePrompt);
    });

    const resetPrompt = document.getElementById("btn-reset-prompt");
    resetPrompt.addEventListener("click", function () {
      T.guard(async function () {
        if (!confirm("기본 프롬프트로 되돌린다.")) { return; }
        await T.api("/api/prompt/reset", { method: "POST" });
        T.toast("되돌렸다.", "ok");
        await load();
      }, resetPrompt);
    });
  });
})();
