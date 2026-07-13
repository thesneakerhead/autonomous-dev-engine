/* Embeddable feedback widget. Drop into any app's page:
 *   <script src="https://your-hub/sdk/feedback.js" data-project="myapp"
 *           data-hub="https://your-hub"></script>
 * Adds a small "Feedback" button that POSTs {project, kind, message, rating,
 * context} to the hub. Context (url, viewport, console errors) is captured
 * automatically to make triage easier. Dependency-free, ~2 KB.
 */
(function () {
  var s = document.currentScript;
  var PROJECT = s.getAttribute("data-project");
  var HUB = (s.getAttribute("data-hub") || "").replace(/\/$/, "");
  if (!PROJECT || !HUB) return;

  // capture recent console errors for context
  var errors = [];
  var _err = console.error;
  console.error = function () { errors.push([].slice.call(arguments).join(" ").slice(0, 300)); if (errors.length > 5) errors.shift(); return _err.apply(console, arguments); };

  function context() {
    return { url: location.href, viewport: innerWidth + "x" + innerHeight,
             ua: navigator.userAgent, console_errors: errors.slice() };
  }

  function send(kind, message, rating) {
    return fetch(HUB + "/feedback", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ project: PROJECT, kind: kind, message: message, rating: rating, context: context() })
    });
  }

  var btn = document.createElement("button");
  btn.textContent = "Feedback";
  btn.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:99999;padding:9px 14px;border:none;border-radius:20px;background:#3b82f6;color:#fff;font:600 13px system-ui;cursor:pointer;box-shadow:0 4px 14px rgba(0,0,0,.25)";
  btn.onclick = function () {
    var msg = prompt("What's on your mind? (bug, idea, anything)");
    if (msg && msg.trim()) send("other", msg.trim()).then(function () { btn.textContent = "Thanks!"; setTimeout(function () { btn.textContent = "Feedback"; }, 2000); });
  };
  addEventListener("DOMContentLoaded", function () { document.body.appendChild(btn); });

  window.Feedback = { send: send };  // programmatic API
})();
