(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("login-form");
    const msg = document.getElementById("login-msg");
    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      msg.textContent = "";
      const btn = form.querySelector("button[type=submit]");
      btn.disabled = true;
      try {
        const res = await fetch("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({
            username: form.username.value.trim(),
            password: form.password.value,
          }),
        });
        const data = await res.json();
        if (!res.ok) { throw new Error(data.detail || "로그인 실패"); }
        window.location.href = "/";
      } catch (err) {
        msg.textContent = err.message;
        msg.className = "err";
      } finally {
        btn.disabled = false;
      }
    });
  });
})();
