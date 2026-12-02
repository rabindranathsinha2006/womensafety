(function () {
  "use strict";

  let cmdMap = null;
  let cmdLayer = null;
  let trendChart = null;
  let statusChart = null;

  function initCommandMap() {
    const el = document.getElementById("adminCommandMap");
    if (!el || typeof L === "undefined") return;
    cmdMap = L.map("adminCommandMap").setView([28.6139, 77.209], 12);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(cmdMap);
    cmdLayer = L.layerGroup().addTo(cmdMap);
  }

  function updateCommandMap(alerts, volunteers) {
    if (!cmdMap || !cmdLayer) return;
    cmdLayer.clearLayers();
    const bounds = [];

    (volunteers || []).forEach((v) => {
      L.circleMarker([v.latitude, v.longitude], {
        radius: 7,
        color: "#0f172a",
        fillColor: v.volunteer_status === "available" ? "#10b981" : "#6d28d9",
        fillOpacity: 0.9,
        weight: 2,
      })
        .bindPopup(
          `<strong>Volunteer: ${SheGuard.escapeHtml(v.full_name)}</strong><br>Status: ${SheGuard.escapeHtml(
            v.volunteer_status
          )}<br>${SheGuard.escapeHtml(v.organization)}`
        )
        .addTo(cmdLayer);
      bounds.push([v.latitude, v.longitude]);
    });

    (alerts || []).forEach((a) => {
      if (a.latitude == null || a.longitude == null) return;
      L.circleMarker([a.latitude, a.longitude], {
        radius: 11,
        color: "#7f1d1d",
        fillColor: "#dc2626",
        fillOpacity: 0.88,
        weight: 3,
      })
        .bindPopup(
          `<strong class="text-danger">${SheGuard.escapeHtml(a.alert_code)}</strong> (${SheGuard.escapeHtml(
            a.status
          )})<br>User: ${SheGuard.escapeHtml(a.victim.full_name)}<br>${SheGuard.escapeHtml(a.victim.phone)}`
        )
        .addTo(cmdLayer);
      bounds.push([a.latitude, a.longitude]);
    });

    if (bounds.length > 0) {
      cmdMap.fitBounds(bounds, { padding: [30, 30], maxZoom: 14 });
    }
  }

  function renderCharts(data) {
    if (typeof Chart === "undefined") return;

    const trendEl = document.getElementById("alertsTrendChart");
    if (trendEl) {
      if (trendChart) trendChart.destroy();
      trendChart = new Chart(trendEl, {
        type: "line",
        data: {
          labels: data.daily_labels,
          datasets: [
            {
              label: "SOS Alerts (Last 7 Days)",
              data: data.daily_counts,
              borderColor: "#6d28d9",
              backgroundColor: "rgba(124, 58, 237, 0.14)",
              tension: 0.35,
              fill: true,
              pointBackgroundColor: "#ec4899",
              pointRadius: 4,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
      });
    }

    const statusEl = document.getElementById("alertsStatusChart");
    if (statusEl) {
      if (statusChart) statusChart.destroy();
      const sb = data.status_breakdown || {};
      statusChart = new Chart(statusEl, {
        type: "doughnut",
        data: {
          labels: ["Active", "Acknowledged", "Dispatched", "Resolved", "Cancelled"],
          datasets: [
            {
              data: [
                sb.ACTIVE || 0,
                sb.ACKNOWLEDGED || 0,
                sb.DISPATCHED || 0,
                sb.RESOLVED || 0,
                sb.CANCELLED || 0,
              ],
              backgroundColor: ["#dc2626", "#7c3aed", "#2563eb", "#10b981", "#94a3b8"],
              borderWidth: 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom" } },
        },
      });
    }
  }

  async function loadAnalytics() {
    try {
      const data = await SheGuard.sgFetch("/api/admin/analytics");
      renderCharts(data);
      updateCommandMap(data.active_alerts, data.volunteers);
    } catch (_) {}
  }

  function bindAdminActions() {
    document.querySelectorAll(".admin-assign-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const code = btn.getAttribute("data-code");
        const select = document.getElementById(`assignSelect-${code}`);
        if (!select || !select.value) {
          SheGuard.showToast("Please select a verified volunteer first.", "warning");
          return;
        }
        try {
          const res = await SheGuard.sgFetch(`/api/admin/alert/${code}/assign`, {
            method: "POST",
            body: JSON.stringify({ volunteer_id: Number(select.value) }),
          });
          SheGuard.showToast(res.message, "success");
          setTimeout(() => window.location.reload(), 700);
        } catch (err) {
          SheGuard.showToast(err.message, "danger");
        }
      });
    });

    document.querySelectorAll(".admin-resolve-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const code = btn.getAttribute("data-code");
        if (!window.confirm(`Force-resolve SOS ${code} and stop live location sharing?`)) return;
        try {
          const res = await SheGuard.sgFetch(`/api/sos/${code}/resolve`, {
            method: "POST",
            body: JSON.stringify({}),
          });
          SheGuard.showToast(res.message, "success");
          setTimeout(() => window.location.reload(), 700);
        } catch (err) {
          SheGuard.showToast(err.message, "danger");
        }
      });
    });
  }

  function initSocket() {
    const socket = SheGuard.createSocket();
    if (!socket) return;
    socket.on("sos_alert_new", (payload) => {
      SheGuard.playAlertTone();
      SheGuard.showToast(`NEW SOS ALERT: ${payload.alert.alert_code}`, "danger");
      loadAnalytics();
    });
    socket.on("sos_alert_updated", () => loadAnalytics());
    socket.on("sos_location_updated", () => loadAnalytics());
    socket.on("sos_alert_closed", () => loadAnalytics());
  }

  document.addEventListener("DOMContentLoaded", () => {
    initCommandMap();
    loadAnalytics();
    bindAdminActions();
    initSocket();
  });
})();
