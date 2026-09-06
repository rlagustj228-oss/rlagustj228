/* 공통 유틸: fetch 래퍼(CSRF 자동 첨부), 토스트, 포맷터 */
(function () {
  "use strict";

  function cookie(name) {
    const m = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return m ? decodeURIComponent(m.pop()) : "";
  }

  function toast(message, type) {
    const box = document.getElementById("toast");
    if (!box) { return; }
    const el = document.createElement("div");
    el.className = "toast " + (type || "");
    el.textContent = message;
    box.appendChild(el);
    setTimeout(function () { el.remove(); }, 4200);
  }

  async function api(path, options) {
    const opt = Object.assign({ method: "GET", headers: {} }, options || {});
    opt.headers = Object.assign({}, opt.headers);
    if (opt.body !== undefined && typeof opt.body !== "string") {
      opt.headers["Content-Type"] = "application/json";
      opt.body = JSON.stringify(opt.body);
    }
    if (opt.method !== "GET" && opt.method !== "HEAD") {
      opt.headers["X-CSRF-Token"] = cookie("ta_csrf");
    }
    opt.credentials = "same-origin";
    const res = await fetch(path, opt);
    if (res.status === 401) {
      window.location.href = "/login";
      throw new Error("로그인이 필요하다.");
    }
    let data = null;
    const text = await res.text();
    if (text) { try { data = JSON.parse(text); } catch (e) { data = { detail: text }; } }
    if (!res.ok) {
      const msg = (data && (data.detail || data.message)) || ("HTTP " + res.status);
      throw new Error(msg);
    }
    return data;
  }

  function fmtDate(value) {
    if (!value) { return "-"; }
    const d = new Date(value);
    if (isNaN(d.getTime())) { return "-"; }
    const p = function (n) { return String(n).padStart(2, "0"); };
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) +
      " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    Object.entries(attrs || {}).forEach(function (pair) {
      if (pair[0] === "class") { node.className = pair[1]; }
      else if (pair[0] === "text") { node.textContent = pair[1]; }
      else if (pair[0].startsWith("on")) { node.addEventListener(pair[0].slice(2), pair[1]); }
      else if (pair[1] !== null && pair[1] !== undefined) { node.setAttribute(pair[0], pair[1]); }
    });
    (children || []).forEach(function (c) {
      node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return node;
  }

  function badge(status) {
    return el("span", { class: "badge s-" + status, text: status });
  }

  async function guard(fn, btn) {
    if (btn) { btn.disabled = true; }
    try { return await fn(); }
    catch (e) { toast(e.message, "err"); return null; }
    finally { if (btn) { btn.disabled = false; } }
  }

  window.TA = { api: api, toast: toast, fmtDate: fmtDate, el: el, badge: badge, guard: guard, cookie: cookie };

  document.addEventListener("DOMContentLoaded", function () {
    const logout = document.getElementById("logout-btn");
    if (logout) {
      logout.addEventListener("click", async function () {
        await guard(async function () {
          await api("/api/auth/logout", { method: "POST" });
          window.location.href = "/login";
        }, logout);
      });
    }
  });
})();
