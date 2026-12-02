from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from app.extensions import db
from app.models import EmergencyAlert, utc_now
from app.utils.geo import calculate_distance_km, validate_coordinates
from app.utils.notifications import broadcast_alert_update, record_timeline_event
from app.utils.security import role_required

volunteer_bp = Blueprint("volunteer", __name__)


def _serialize_alerts_for_volunteer(volunteer):
    open_alerts = (
        EmergencyAlert.query.filter(EmergencyAlert.status.in_(EmergencyAlert.ACTIVE_STATUSES))
        .order_by(EmergencyAlert.created_at.desc())
        .all()
    )
    items = []
    for alert in open_alerts:
        payload = alert.to_dict(include_location=alert.location_sharing_active, include_details=True)
        if volunteer.latitude is not None and volunteer.longitude is not None:
            payload["distance_km"] = round(
                calculate_distance_km(
                    volunteer.latitude,
                    volunteer.longitude,
                    alert.latitude,
                    alert.longitude,
                ),
                2,
            )
        else:
            payload["distance_km"] = None
        items.append(payload)
    items.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 9999))
    return items


@volunteer_bp.route("/volunteer/dashboard")
@login_required
@role_required("volunteer")
def dashboard():
    alerts = _serialize_alerts_for_volunteer(current_user) if current_user.is_verified else []
    assigned_active = (
        EmergencyAlert.query.filter(
            EmergencyAlert.assigned_volunteer_id == current_user.id,
            EmergencyAlert.status.in_(EmergencyAlert.ACTIVE_STATUSES),
        )
        .order_by(EmergencyAlert.created_at.desc())
        .first()
    )
    total_responded = EmergencyAlert.query.filter_by(assigned_volunteer_id=current_user.id).count()
    resolved_count = EmergencyAlert.query.filter_by(
        assigned_volunteer_id=current_user.id, status="RESOLVED"
    ).count()

    return render_template(
        "volunteer/dashboard.html",
        active_alerts=alerts,
        assigned_active=assigned_active,
        stats={"total_responded": total_responded, "resolved_count": resolved_count},
    )


@volunteer_bp.route("/volunteer/history")
@login_required
@role_required("volunteer")
def history():
    alerts = (
        EmergencyAlert.query.filter_by(assigned_volunteer_id=current_user.id)
        .order_by(EmergencyAlert.created_at.desc())
        .all()
    )
    return render_template("volunteer/history.html", alerts=alerts)


@volunteer_bp.route("/api/volunteer/status", methods=["POST"])
@login_required
@role_required("volunteer")
def api_volunteer_status():
    if not current_user.is_verified:
        return jsonify({"error": "Your volunteer account is awaiting administrator verification."}), 403

    data = request.get_json(silent=True) or {}
    new_status = data.get("volunteer_status")
    if new_status in ("available", "busy", "offline"):
        current_user.volunteer_status = new_status

    if "latitude" in data and "longitude" in data:
        coords = validate_coordinates(data.get("latitude"), data.get("longitude"))
        if not coords:
            return jsonify({"error": "Invalid responder coordinates."}), 400
        current_user.latitude, current_user.longitude = coords
        current_user.last_location_at = utc_now()

    db.session.commit()
    return jsonify(
        {
            "message": "Responder availability updated.",
            "volunteer_status": current_user.volunteer_status,
            "latitude": current_user.latitude,
            "longitude": current_user.longitude,
        }
    )


@volunteer_bp.route("/api/volunteer/alerts", methods=["GET"])
@login_required
@role_required("volunteer")
def api_volunteer_alerts():
    if not current_user.is_verified:
        return jsonify({"alerts": [], "verified": False})
    return jsonify({"alerts": _serialize_alerts_for_volunteer(current_user), "verified": True})


@volunteer_bp.route("/api/volunteer/alert/<alert_code>/respond", methods=["POST"])
@login_required
@role_required("volunteer")
def api_volunteer_respond(alert_code):
    if not current_user.is_verified:
        return jsonify({"error": "Only verified volunteers can respond to SOS alerts."}), 403

    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first_or_404()
    if not alert.is_open:
        return jsonify({"error": "This incident is already closed."}), 409

    data = request.get_json(silent=True) or {}
    action = (data.get("action") or "").upper()
    note = (data.get("note") or "").strip()[:300]

    if action == "ACKNOWLEDGE":
        if alert.assigned_volunteer_id and alert.assigned_volunteer_id != current_user.id:
            return jsonify({"error": "Another verified volunteer has already accepted this alert."}), 409
        alert.assigned_volunteer_id = current_user.id
        alert.status = "ACKNOWLEDGED"
        alert.acknowledged_at = alert.acknowledged_at or utc_now()
        current_user.volunteer_status = "busy"
        record_timeline_event(
            alert,
            current_user.id,
            current_user.full_name,
            "VOLUNTEER_ACKNOWLEDGED",
            note or f"Volunteer {current_user.full_name} accepted the SOS alert.",
        )
    elif action == "DISPATCH":
        if alert.assigned_volunteer_id and alert.assigned_volunteer_id != current_user.id:
            return jsonify({"error": "Only the assigned volunteer can mark en route."}), 403
        alert.assigned_volunteer_id = current_user.id
        alert.status = "DISPATCHED"
        alert.acknowledged_at = alert.acknowledged_at or utc_now()
        current_user.volunteer_status = "busy"
        record_timeline_event(
            alert,
            current_user.id,
            current_user.full_name,
            "RESPONDER_DISPATCHED",
            note or f"Responder {current_user.full_name} is en route to location.",
        )
    elif action == "RESOLVE":
        if alert.assigned_volunteer_id != current_user.id:
            return jsonify({"error": "Only the assigned responder can resolve this incident."}), 403
        alert.stop_location_sharing("RESOLVED")
        current_user.volunteer_status = "available"
        record_timeline_event(
            alert,
            current_user.id,
            current_user.full_name,
            "SOS_RESOLVED",
            note or f"Responder {current_user.full_name} confirmed user safety and closed incident.",
        )
        db.session.commit()
        broadcast_alert_update(alert, event_name="sos_alert_closed")
        return jsonify(
            {
                "message": "Incident resolved and location sharing stopped.",
                "alert": alert.to_dict(include_location=False, include_details=True),
            }
        )
    else:
        return jsonify({"error": "Invalid action. Use ACKNOWLEDGE, DISPATCH, or RESOLVE."}), 400

    db.session.commit()
    broadcast_alert_update(alert)
    return jsonify(
        {
            "message": f"Alert updated to {alert.status}.",
            "alert": alert.to_dict(include_location=alert.location_sharing_active, include_details=True),
        }
    )
