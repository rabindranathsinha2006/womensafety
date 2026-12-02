(function () {
  "use strict";

  const cfg = window.SHEGUARD_USER_CFG || {};
  let map = null;
  let userMarker = null;
  let trailLine = null;
  let volunteerLayer = null;
  let currentCoords = {
    lat: cfg.defaultLat || 28.6139,
    lon: cfg.defaultLon || 77.209,
    accuracy_m: null,
    isLiveGps: false,
  };
  let activeAlert = cfg.activeAlert || null;
  let watchId = null;
  let periodicTimer = null;
  let socket = null;

  const els = {
    sosBtn: document.getElementById("sosTriggerBtn"),
    sosBtnLabel: document.getElementById("sosBtnLabel"),
    sosSubLabel: document.getElementById("sosBtnSubLabel"),
    gpsBadge: document.getElementById("gpsStatusBadge"),
    coordsText: document.getElementById("liveCoordsText"),
    nearbyCount: document.getElementById("nearbyVolunteersCount"),
    activePanel: document.getElementById("activeEmergencyPanel"),
    confirmationAlertCode: document.getElementById("activeAlertCode"),
    confirmationStatus: document.getElementById("activeAlertStatus"),
    confirmationTime: document.getElementById("activeAlertTime"),
    assignedResponderBox: document.getElementById("assignedResponderBox"),
    timelineList: document.getElementById("activeAlertTimeline"),
    sharingBadge: document.getElementById("locationSharingBadge"),
    noteInput: document.getElementById("sosQuickNote"),
    cancelBtn: document.getElementById("cancelSosBtn"),
    resolveBtn: document.getElementById("resolveSosBtn"),
    updateNoteBtn: document.getElementById("updateNoteBtn"),
    refreshGpsBtn: document.getElementById("refreshGpsBtn"),
  };

  function initMap() {
    if (!document.getElementById("userSafetyMap") || typeof L === "undefined") return;
    const initLat = activeAlert ? activeAlert.latitude : currentCoords.lat;
    const initLon = activeAlert ? activeAlert.longitude : currentCoords.lon;

    map = L.map("userSafetyMap").setView([initLat, initLon], 14);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    volunteerLayer = L.layerGroup().addTo(map);
    updateUserMarker(initLat, initLon, activeAlert ? "Active SOS Location" : "Your Current Location");

    if (activeAlert && Array.isArray(activeAlert.trail) && activeAlert.trail.length > 0) {
      const pts = activeAlert.trail.map((p) => [p.lat, p.lon]);
      trailLine = L.polyline(pts, { color: "#dc2626", weight: 4, opacity: 0.75 }).addTo(map);
    }
  }

  function updateUserMarker(lat, lon, label) {
    if (!map) return;
    if (!userMarker) {
      userMarker = L.circleMarker([lat, lon], {
        radius: 10,
        color: activeAlert ? "#dc2626" : "#6d28d9",
        fillColor: activeAlert ? "#ef4444" : "#7c3aed",
        fillOpacity: 0.88,
        weight: 3,
      }).addTo(map);
    } else {
      userMarker.setLatLng([lat, lon]);
      userMarker.setStyle({
        color: activeAlert ? "#dc2626" : "#6d28d9",
        fillColor: activeAlert ? "#ef4444" : "#7c3aed",
      });
    }
    userMarker.bindPopup(label || "Your Location");
    map.setView([lat, lon], map.getZoom());
  }

  async function loadNearbyVolunteers(lat, lon) {
    try {
      const data = await SheGuard.sgFetch(`/api/nearby-volunteers?lat=${lat}&lon=${lon}`);
      if (els.nearbyCount) {
        els.nearbyCount.textContent = `${data.count} verified within ${data.radius_km} km`;
      }
      if (volunteerLayer) {
        volunteerLayer.clearLayers();
        (data.volunteers || []).forEach((v) => {
          L.circleMarker([v.latitude, v.longitude], {
            radius: 7,
            color: "#0f172a",
            fillColor: "#10b981",
            fillOpacity: 0.9,
            weight: 2,
          })
            .bindPopup(
              `<strong>${SheGuard.escapeHtml(v.name)}</strong><br>${SheGuard.escapeHtml(
                v.organization
              )}<br>Distance: ${v.distance_km} km`
            )
            .addTo(volunteerLayer);
        });
      }
    } catch (_) {
      // Non-blocking
    }
  }

  function setGpsIndicator(text, badgeClass) {
    if (!els.gpsBadge) return;
    els.gpsBadge.className = `badge ${badgeClass}`;
    els.gpsBadge.textContent = text;
  }

  function requestSingleLocation() {
    return new Promise((resolve) => {
      if (!navigator.geolocation) {
        setGpsIndicator("GPS Unavailable (Fallback Coords)", "text-bg-warning");
        resolve(currentCoords);
        return;
      }
      setGpsIndicator("Locating...", "text-bg-secondary");
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          currentCoords = {
            lat: pos.coords.latitude,
            lon: pos.coords.longitude,
            accuracy_m: Math.round(pos.coords.accuracy || 0),
            isLiveGps: true,
          };
          setGpsIndicator(`GPS Locked (±${currentCoords.accuracy_m}m)`, "text-bg-success");
          if (els.coordsText) {
            els.coordsText.textContent = `${currentCoords.lat.toFixed(5)}, ${currentCoords.lon.toFixed(5)}`;
          }
          updateUserMarker(currentCoords.lat, currentCoords.lon);
          loadNearbyVolunteers(currentCoords.lat, currentCoords.lon);
          resolve(currentCoords);
        },
        () => {
          setGpsIndicator("Permission Denied (Using Saved Coords)", "text-bg-warning");
          if (els.coordsText) {
            els.coordsText.textContent = `${currentCoords.lat.toFixed(5)}, ${currentCoords.lon.toFixed(5)} (Saved)`;
          }
          loadNearbyVolunteers(currentCoords.lat, currentCoords.lon);
          resolve(currentCoords);
        },
        { enableHighAccuracy: true, timeout: 8000, maximumAge: 10000 }
      );
    });
  }

  async function pushLocationUpdate(lat, lon, accuracy_m) {
    if (!activeAlert || !activeAlert.is_open || !activeAlert.location_sharing_active) return;
    try {
      await SheGuard.sgFetch(`/api/sos/${activeAlert.alert_code}/location`, {
        method: "POST",
        body: JSON.stringify({ latitude: lat, longitude: lon, accuracy_m }),
      });
      if (trailLine) {
        trailLine.addLatLng([lat, lon]);
      } else if (map) {
        trailLine = L.polyline([[lat, lon]], { color: "#dc2626", weight: 4, opacity: 0.75 }).addTo(map);
      }
      updateUserMarker(lat, lon, `Live SOS (${activeAlert.alert_code})`);
    } catch (_) {
      // Stop if server indicates closed
    }
  }

  function startLiveSharing() {
    stopLiveSharing();
    if (!activeAlert || !activeAlert.is_open || !activeAlert.location_sharing_active) return;

    if (navigator.geolocation) {
      watchId = navigator.geolocation.watchPosition(
        (pos) => {
          currentCoords.lat = pos.coords.latitude;
          currentCoords.lon = pos.coords.longitude;
          currentCoords.accuracy_m = Math.round(pos.coords.accuracy || 0);
          currentCoords.isLiveGps = true;
          if (els.coordsText) {
            els.coordsText.textContent = `${currentCoords.lat.toFixed(5)}, ${currentCoords.lon.toFixed(5)}`;
          }
        },
        () => {},
        { enableHighAccuracy: true, maximumAge: 5000 }
      );
    }

    periodicTimer = setInterval(() => {
      pushLocationUpdate(currentCoords.lat, currentCoords.lon, currentCoords.accuracy_m);
    }, 10000);
  }

  function stopLiveSharing() {
    if (watchId !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchId);
      watchId = null;
    }
    if (periodicTimer !== null) {
      clearInterval(periodicTimer);
      periodicTimer = null;
    }
  }

  function renderActiveAlert(alert) {
    activeAlert = alert;
    if (!alert || !alert.is_open) {
      stopLiveSharing();
      if (els.activePanel) els.activePanel.classList.add("d-none");
      if (els.sosBtn) {
        els.sosBtn.classList.remove("is-active");
        els.sosBtn.disabled = false;
      }
      if (els.sosBtnLabel) els.sosBtnLabel.textContent = "TAP SOS";
      if (els.sosSubLabel) els.sosSubLabel.textContent = "Instant Help & Live GPS";
      if (els.sharingBadge) {
        els.sharingBadge.className = "badge text-bg-secondary";
        els.sharingBadge.textContent = "Location Sharing Stopped";
      }
      return;
    }

    if (els.activePanel) els.activePanel.classList.remove("d-none");
    if (els.sosBtn) {
      els.sosBtn.classList.add("is-active");
      els.sosBtn.disabled = true;
    }
    if (els.sosBtnLabel) els.sosBtnLabel.textContent = "SOS ACTIVE";
    if (els.sosSubLabel) els.sosSubLabel.textContent = alert.alert_code;
    if (els.confirmationAlertCode) els.confirmationAlertCode.textContent = alert.alert_code;
    if (els.confirmationStatus) {
      els.confirmationStatus.textContent = alert.status;
      els.confirmationStatus.className = `status-badge status-${alert.status}`;
    }
    if (els.confirmationTime) els.confirmationTime.textContent = SheGuard.formatUtcTime(alert.created_at);
    if (els.sharingBadge) {
      els.sharingBadge.className = alert.location_sharing_active
        ? "badge text-bg-danger"
        : "badge text-bg-secondary";
      els.sharingBadge.textContent = alert.location_sharing_active
        ? "Live Location Sharing ON"
        : "Location Sharing OFF";
    }

    if (els.assignedResponderBox) {
      if (alert.assigned_volunteer) {
        const v = alert.assigned_volunteer;
        els.assignedResponderBox.innerHTML = `
          <div class="alert alert-light border d-flex align-items-center justify-content-between mb-0">
            <div>
              <div class="fw-bold text-sg-purple"><i class="bi bi-shield-check me-1"></i>Assigned Responder: ${SheGuard.escapeHtml(v.full_name)}</div>
              <small class="text-muted">${SheGuard.escapeHtml(v.organization)} &bull; ${SheGuard.escapeHtml(v.phone)}</small>
            </div>
            <span class="badge text-bg-primary">${SheGuard.escapeHtml(alert.status)}</span>
          </div>`;
      } else {
        els.assignedResponderBox.innerHTML = `
          <div class="alert alert-warning mb-0 py-2">
            <i class="bi bi-broadcast me-1"></i> Waiting for nearest verified volunteer to accept your SOS...
          </div>`;
      }
    }

    if (els.timelineList && Array.isArray(alert.timeline)) {
      els.timelineList.innerHTML = alert.timeline
        .slice(0, 6)
        .map(
          (ev) => `
          <li class="list-group-item px-0 py-2 border-0 border-bottom small">
            <div class="d-flex justify-content-between">
              <strong class="text-dark">${SheGuard.escapeHtml(ev.event_type)}</strong>
              <span class="text-muted">${SheGuard.formatUtcTime(ev.created_at)}</span>
            </div>
            <div class="text-muted">${SheGuard.escapeHtml(ev.details)}</div>
          </li>`
        )
        .join("");
    }

    if (socket) {
      socket.emit("join_alert_room", { alert_code: alert.alert_code });
    }
    startLiveSharing();
  }

  async function handleTriggerSos() {
    if (activeAlert && activeAlert.is_open) return;
    if (els.sosBtn) els.sosBtn.disabled = true;
    if (els.sosSubLabel) els.sosSubLabel.textContent = "Acquiring GPS...";

    const coords = await requestSingleLocation();
    try {
      const note = els.noteInput ? els.noteInput.value.trim() : "";
      const res = await SheGuard.sgFetch("/api/sos/trigger", {
        method: "POST",
        body: JSON.stringify({
          latitude: coords.lat,
          longitude: coords.lon,
          accuracy_m: coords.accuracy_m,
          note: note,
        }),
      });
      SheGuard.showToast(res.message, "danger");
      renderActiveAlert(res.alert);
      updateUserMarker(res.alert.latitude, res.alert.longitude, `Active SOS (${res.alert.alert_code})`);
    } catch (err) {
      SheGuard.showToast(err.message, "danger");
      if (els.sosBtn) els.sosBtn.disabled = false;
      if (els.sosSubLabel) els.sosSubLabel.textContent = "Instant Help & Live GPS";
    }
  }

  async function closeActiveAlert(endpoint, confirmText) {
    if (!activeAlert) return;
    if (!window.confirm(confirmText)) return;
    try {
      const res = await SheGuard.sgFetch(`/api/sos/${activeAlert.alert_code}/${endpoint}`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      SheGuard.showToast(res.message, "success");
      renderActiveAlert(res.alert);
      updateUserMarker(currentCoords.lat, currentCoords.lon, "Your Location (Sharing Stopped)");
    } catch (err) {
      SheGuard.showToast(err.message, "danger");
    }
  }

  function initSocket() {
    socket = SheGuard.createSocket();
    if (!socket) return;
    socket.on("sos_alert_updated", (payload) => {
      if (payload && payload.alert) {
        renderActiveAlert(payload.alert);
        SheGuard.showToast(`Alert ${payload.alert.alert_code} updated: ${payload.alert.status}`, "info");
      }
    });
    socket.on("sos_alert_closed", (payload) => {
      if (payload && payload.alert) {
        renderActiveAlert(payload.alert);
        SheGuard.showToast(`Alert ${payload.alert.alert_code} closed. Location sharing stopped.`, "success");
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initMap();
    initSocket();
    requestSingleLocation();

    if (activeAlert && activeAlert.is_open) {
      renderActiveAlert(activeAlert);
    }

    if (els.sosBtn) els.sosBtn.addEventListener("click", handleTriggerSos);
    if (els.refreshGpsBtn) els.refreshGpsBtn.addEventListener("click", requestSingleLocation);
    if (els.cancelBtn) {
      els.cancelBtn.addEventListener("click", () =>
        closeActiveAlert("cancel", "Cancel this SOS alert and stop sharing your live location?")
      );
    }
    if (els.resolveBtn) {
      els.resolveBtn.addEventListener("click", () =>
        closeActiveAlert("resolve", "Confirm you are safe, resolve this emergency, and stop location sharing?")
      );
    }
    if (els.updateNoteBtn) {
      els.updateNoteBtn.addEventListener("click", async () => {
        if (!activeAlert || !els.noteInput) return;
        try {
          const res = await SheGuard.sgFetch(`/api/sos/${activeAlert.alert_code}/note`, {
            method: "POST",
            body: JSON.stringify({ note: els.noteInput.value }),
          });
          SheGuard.showToast(res.message, "success");
          renderActiveAlert(res.alert);
        } catch (err) {
          SheGuard.showToast(err.message, "danger");
        }
      });
    }
  });
})();
