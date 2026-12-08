(function () {
  // mobile menu
  var btn = document.querySelector("[data-menu-btn]"), nav = document.querySelector("[data-nav]");
  if (btn && nav) btn.addEventListener("click", function () {
    var open = nav.classList.toggle("open"); btn.setAttribute("aria-expanded", open ? "true" : "false");
  });
  // chat widget
  var chat = document.querySelector("[data-chat]");
  if (chat) {
    var panel = chat.querySelector(".chat__panel");
    var set = function (o) { chat.classList.toggle("open", o); panel.setAttribute("aria-hidden", o ? "false" : "true"); };
    chat.querySelector("[data-chat-open]").addEventListener("click", function (e) { e.stopPropagation(); set(!chat.classList.contains("open")); });
    chat.querySelector("[data-chat-close]").addEventListener("click", function () { set(false); });
    document.addEventListener("click", function (e) { if (!chat.contains(e.target)) set(false); });
  }
  // contact forms -> account function (contact/submit)
  document.querySelectorAll("[data-contact-form]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var st = f.querySelector(".form-status"), b = f.querySelector("button");
      var d = { name: f.name.value.trim(), email: f.email.value.trim(), message: f.message.value.trim(), website: f.website.value, page: location.pathname };
      if (!d.name || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(d.email) || !d.message) { st.className = "form-status err"; st.textContent = "Please fill in your name, a valid email and your message."; return; }
      b.disabled = true; st.className = "form-status"; st.textContent = "Sending…";
      fetch(window.NA_API_BASE + "/contact/submit", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok && j.success, j: j }; }); })
        .then(function (r) {
          if (r.ok) { st.className = "form-status ok"; st.textContent = "Thank you! Your message has been sent. We will get back to you soon."; f.reset(); }
          else { st.className = "form-status err"; st.textContent = (r.j && r.j.message) || "Sending failed. Please try again or contact us on WhatsApp."; }
        })
        .catch(function () { st.className = "form-status err"; st.textContent = "Network error. Please try again or contact us on WhatsApp."; })
        .finally(function () { b.disabled = false; });
    });
  });
})();
