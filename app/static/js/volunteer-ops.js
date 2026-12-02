(function () {
  "use strict";

  const cfg = window.SHEGUARD_VOL_CFG || {};
  let map = null;
  let markersLayer = null;
  let selfMarker = null;
  let socket = null;
  let alertsData = cfg.initialAlerts || [];
  let myCoords = {
    lat: cfg.lat || 28.6258,
    lon: cfg.lon || 77.2342,
  };

  function initMap() {
    const el = document.getElementById("volunteerOpsMap");
    if (!el || typeof L === "undefined") return;
    map = L.map("volunteerOpsMap").setView([myCoords.lat, myCoords.lon], 13);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);
    markersLayer = L.layerGroup().addTo(map);
    renderMapMarkers();
  }

  function renderMapMarkers() {
    if (!map || !markersLayer) return;
    markersLayer.clearLayers();

    if (myCoords.lat && myCoords.lon) {
      selfMarker = L.circleMarker([myCoords.lat, myCoords.lon], {
        radius: 9,
        color: "#0f172a",
        fillColor: "#7c3aed",
        fillOpacity: 0.9,
        weight: 3,
      })
        .bindPopup("<strong>Your Responder Position</strong>")
        .addTo(markersLayer);
    }

    alertsData.forEach((a) => {
      if (!a.is_open || !a.location_sharing_active || a.latitude == null || a.longitude == null) return;
      const distStr = a.distance_km != null ? `<br>Distance: <strong>${a.distance_km} km</strong>` : "";
      L.circleMarker([a.latitude, a.longitude], {
        radius: 11,
        color: "#991b1b",
        fillColor: "#dc2626",
        fillOpacity: 0.85,
        weight: 3,
      })
        .bindPopup(
          `<strong class="text-danger">${SheGuard.escapeHtml(a.alert_code)} (${SheGuard.escapeHtml(
            a.status
          )})</strong><br>${SheGuard.escapeHtml(a.victim.full_name)}<br>${SheGuard.escapeHtml(
            a.victim.phone
          )}${distStr}`
        )
        .addTo(markersLayer);

      if (Array.isArray(a.trail) && a.trail.length > 1) {
        L.polyline(
          a.trail.map((p) => [p.lat, p.lon]),
          { color: "#dc2626", weight: 3, dashArray: "5, 6" }
        ).addTo(markersLayer);
      }
    });
  }

  function renderAlertsList() {
    const container = document.getElementById("volunteerAlertsFeed");
    const countBadge = document.getElementById("openAlertsCountBadge");
    if (!container) return;

    const openAlerts = alertsData.filter((a) => a.is_open);
    if (countBadge) countBadge.textContent = openAlerts.length;

    if (openAlerts.length === 0) {
      container.innerHTML = `
        <div class="text-center py-5 text-muted">
          <i class="bi bi-shield-check fs-1 text-sg-purple d-block mb-2"></i>
          <div class="fw-semibold">All clear right now</div>
          <small>Active SOS alerts within range appear here instantaneously.</small>
        </div>`;
      return;
    }

    container.innerHTML = openAlerts
      .map((a) => {
        const distBadge =
          a.distance_km != null
            ? `<span class="badge text-bg-dark"><i class="bi bi-geo-alt me-1"></i>${a.distance_km} km away</span>`
            : "";
        const assignedToMe = a.assigned_volunteer && a.assigned_volunteer.id === cfg.userId;
        const assignedOther = a.assigned_volunteer && a.assigned_volunteer.id !== cfg.userId;
        const contactsHtml = (a.emergency_contacts || [])
          .map(
            (c) =>
              `<span class="badge bg-light text-dark border me-1">${SheGuard.escapeHtml(
                c.name
              )} (${SheGuard.escapeHtml(c.phone)})</span>`
          )
          .join("");

        let actionButtons = "";
        if (!a.assigned_volunteer) {
          actionButtons = `<button class="btn btn-sm btn-sg-primary vol-action-btn" data-code="${a.alert_code}" data-action="ACKNOWLEDGE">
            <i class="bi bi-check2-circle me-1"></i>Accept & Respond
          </button>`;
        } else if (assignedToMe) {
          actionButtons = `
            ${
              a.status !== "DISPATCHED"
                ? `<button class="btn btn-sm btn-primary vol-action-btn" data-code="${a.alert_code}" data-action="DISPATCH">
                    <i class="bi bi-send me-1"></i>Mark En Route
                   </button>`
                : ""
            }
            <button class="btn btn-sm btn-success vol-action-btn" data-code="${a.alert_code}" data-action="RESOLVE">
              <i class="bi bi-shield-check me-1"></i>Mark Safe & Resolve
            </button>`;
        } else if (assignedOther) {
          actionButtons = `<span class="badge text-bg-secondary">Assigned to ${SheGuard.escapeHtml(
            a.assigned_volunteer.full_name
          )}</span>`;
        }

        const coordsLabel = a.location_sharing_active
          ? `${Number(a.latitude).toFixed(5)}, ${Number(a.longitude).toFixed(5)}`
          : "Location sharing stopped";

        return `
          <div class="border rounded-4 p-3 mb-3 ${a.status === "ACTIVE" ? "border-danger bg-danger-subtle bg-opacity-10" : "bg-white"}">
            <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
              <div>
                <span class="status-badge status-${a.status} me-2">${SheGuard.escapeHtml(a.status)}</span>
                <strong class="text-dark">${SheGuard.escapeHtml(a.alert_code)}</strong>
                ${distBadge}
              </div>
              <small class="text-muted">${SheGuard.formatUtcTime(a.created_at)}</small>
            </div>
            <div class="row g-2 small mb-2">
              <div class="col-md-6">
                <div><strong>Person:</strong> ${SheGuard.escapeHtml(a.victim.full_name)}</div>
                <div><strong>Phone:</strong> <a href="tel:${SheGuard.escapeHtml(a.victim.phone)}">${SheGuard.escapeHtml(
          a.victim.phone
        )}</a></div>
                <div><strong>Blood Group:</strong> ${SheGuard.escapeHtml(a.victim.blood_group)}</div>
              </div>
              <div class="col-md-6">
                <div><strong>Live GPS:</strong> ${coordsLabel}</div>
                <div><strong>Note:</strong> ${SheGuard.escapeHtml(a.note || "-")}</div>
                <div class="mt-1">${contactsHtml}</div>
              </div>
            </div>
            <div class="d-flex flex-wrap gap-2 mt-2">${actionButtons}</div>
          </div>`;
      })
      .join("");

    container.querySelectorAll(".vol-action-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const code = btn.getAttribute("data-code");
        const action = btn.getAttribute("data-action");
        btn.disabled = true;
        try {
          const res = await SheGuard.sgFetch(`/api/volunteer/alert/${code}/respond`, {
            method: "POST",
            body: JSON.stringify({ action }),
          });
          SheGuard.showToast(res.message, "success");
          await refreshAlerts();
        } catch (err) {
          SheGuard.showToast(err.message, "danger");
          btn.disabled = false;
        }
      });
    });
  }

  async function refreshAlerts() {
    try {
      const data = await SheGuard.sgFetch("/api/volunteer/alerts");
      alertsData = data.alerts || [];
      renderAlertsList();
      renderMapMarkers();
    } catch (_) {}
  }

  async function updateAvailability(status, coordsOverride) {
    const payload = { volunteer_status: status };
    if (coordsOverride) {
      payload.latitude = coordsOverride.lat;
      payload.longitude = coordsOverride.lon;
    }
    try {
      const res = await SheGuard.sgFetch("/api/volunteer/status", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      SheGuard.showToast(`Status set to ${res.volunteer_status.toUpperCase()}`, "info");
      await refreshAlerts();
    } catch (err) {
      SheGuard.showToast(err.message, "danger");
    }
  }

  function syncResponderGps() {
    if (!navigator.geolocation) {
      SheGuard.showToast("Browser Geolocation unavailable.", "warning");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        myCoords = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        const statusSel = document.getElementById("volunteerStatusSelect");
        await updateAvailability(statusSel ? statusSel.value : "available", myCoords);
        if (map) map.setView([myCoords.lat, myCoords.lon], 13);
      },
      () => {
        SheGuard.showToast("Could not obtain GPS permission. Using profile coordinates.", "warning");
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  function initSocket() {
    socket = SheGuard.createSocket();
    if (!socket) return;
    socket.on("sos_alert_new", (payload) => {
      SheGuard.playAlertTone();
      SheGuard.showToast(
        `URGENT SOS ${payload.alert.alert_code} from ${payload.alert.victim.full_name}`,
        "danger"
      );
      refreshAlerts();
    });
    socket.on("sos_alert_updated", () => refreshAlerts());
    socket.on("sos_location_updated", () => refreshAlerts());
    socket.on("sos_alert_closed", () => refreshAlerts());
  }

  document.addEventListener("DOMContentLoaded", () => {
    initMap();
    renderAlertsList();
    initSocket();

    const statusSel = document.getElementById("volunteerStatusSelect");
    if (statusSel) {
      statusSel.addEventListener("change", () => updateAvailability(statusSel.value));
    }
    const syncBtn = document.getElementById("syncResponderGpsBtn");
    if (syncBtn) syncBtn.addEventListener("click", syncResponderGps);
  });
})();
