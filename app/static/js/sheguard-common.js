(function (window) {
  "use strict";

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  async function sgFetch(url, options = {}) {
    const headers = Object.assign(
      {
        "Content-Type": "application/json",
        "X-CSRFToken": getCsrfToken(),
      },
      options.headers || {}
    );
    const response = await fetch(url, Object.assign({}, options, { headers }));
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || data.message || `Request failed (${response.status})`);
    }
    return data;
  }

  function showToast(message, variant = "primary") {
    const container = document.getElementById("sgToastContainer");
    if (!container) return;

    const bgMap = {
      danger: "text-bg-danger",
      success: "text-bg-success",
      warning: "text-bg-warning",
      info: "text-bg-info",
      primary: "text-bg-dark",
    };
    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center ${bgMap[variant] || "text-bg-dark"} border-0 mb-2`;
    toastEl.setAttribute("role", "alert");
    toastEl.innerHTML = `
      <div class="d-flex">
        <div class="toast-body fw-medium">${escapeHtml(message)}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
      </div>
    `;
    container.appendChild(toastEl);
    const bsToast = new bootstrap.Toast(toastEl, { delay: 5000 });
    bsToast.show();
    toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function playAlertTone() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(780, ctx.currentTime);
      osc.frequency.setValueAtTime(980, ctx.currentTime + 0.14);
      gain.gain.setValueAtTime(0.08, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.4);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.4);
    } catch (_) {
      // Ignore audio autoplay blocks
    }
  }

  function createSocket() {
    if (typeof io === "undefined") return null;
    return io({ transports: ["websocket", "polling"] });
  }

  function formatUtcTime(isoString) {
    if (!isoString) return "-";
    const dt = new Date(isoString);
    return isNaN(dt.getTime()) ? isoString : dt.toLocaleString();
  }

  window.SheGuard = {
    sgFetch,
    showToast,
    escapeHtml,
    playAlertTone,
    createSocket,
    formatUtcTime,
  };
})(window);
