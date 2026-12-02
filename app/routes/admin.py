from collections import Counter
from datetime import timedelta
import os

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import AlertNotification, ContactMessage, EmergencyAlert, User, utc_now
from app.utils.notifications import broadcast_alert_update, record_timeline_event
from app.utils.security import role_required

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin/dashboard")
@login_required
@role_required("admin")
def dashboard():
    active_alerts = (
        EmergencyAlert.query.filter(EmergencyAlert.status.in_(EmergencyAlert.ACTIVE_STATUSES))
        .order_by(EmergencyAlert.created_at.desc())
        .all()
    )
    all_recent_alerts = EmergencyAlert.query.order_by(EmergencyAlert.created_at.desc()).limit(15).all()
    verified_volunteers = User.query.filter_by(role="volunteer", is_verified=True, is_active=True).all()
    pending_volunteers_count = User.query.filter_by(role="volunteer", is_verified=False).count()

    # Average acknowledgement time in minutes
    acked = EmergencyAlert.query.filter(EmergencyAlert.acknowledged_at.isnot(None)).all()
    if acked:
        avg_min = sum((a.acknowledged_at - a.created_at).total_seconds() / 60.0 for a in acked) / len(acked)
    else:
        avg_min = 0.0

    kpis = {
        "active_sos": len(active_alerts),
        "total_alerts": EmergencyAlert.query.count(),
        "verified_volunteers": len(verified_volunteers),
        "pending_volunteers": pending_volunteers_count,
        "total_users": User.query.filter_by(role="user").count(),
        "avg_response_min": round(avg_min, 1),
    }

    return render_template(
        "admin/dashboard.html",
        kpis=kpis,
        active_alerts=active_alerts,
        recent_alerts=all_recent_alerts,
        verified_volunteers=verified_volunteers,
    )


@admin_bp.route("/admin/volunteers")
@login_required
@role_required("admin")
def volunteers():
    all_volunteers = User.query.filter_by(role="volunteer").order_by(User.is_verified.asc(), User.created_at.desc()).all()
    return render_template("admin/volunteers.html", volunteers=all_volunteers)


@admin_bp.route("/admin/volunteers/<int:user_id>/toggle-verify", methods=["POST"])
@login_required
@role_required("admin")
def toggle_verify_volunteer(user_id):
    volunteer = User.query.filter_by(id=user_id, role="volunteer").first_or_404()
    volunteer.is_verified = not volunteer.is_verified
    if not volunteer.is_verified:
        volunteer.volunteer_status = "offline"
    db.session.commit()
    state = "verified" if volunteer.is_verified else "unverified"
    flash(f"Volunteer {volunteer.full_name} marked as {state}.", "success")
    return redirect(url_for("admin.volunteers"))


@admin_bp.route("/admin/users")
@login_required
@role_required("admin")
def users():
    all_users = User.query.filter_by(role="user").order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=all_users)


@admin_bp.route("/admin/users/<int:user_id>/toggle-active", methods=["POST"])
@login_required
@role_required("admin")
def toggle_active_user(user_id):
    target = User.query.get_or_404(user_id)
    if target.id == current_user.id:
        flash("You cannot deactivate your own admin account.", "warning")
        return redirect(request.referrer or url_for("admin.dashboard"))
    target.is_active = not target.is_active
    db.session.commit()
    flash(
        f"Account {target.email} {'activated' if target.is_active else 'suspended'}.",
        "info",
    )
    return redirect(request.referrer or url_for("admin.users"))


@admin_bp.route("/admin/messages")
@login_required
@role_required("admin")
def messages():
    inbox = ContactMessage.query.order_by(ContactMessage.created_at.desc()).all()
    return render_template("admin/messages.html", messages=inbox)


@admin_bp.route("/admin/messages/<int:msg_id>/mark-reviewed", methods=["POST"])
@login_required
@role_required("admin")
def mark_message_reviewed(msg_id):
    msg = ContactMessage.query.get_or_404(msg_id)
    msg.status = "REVIEWED"
    db.session.commit()
    flash("Contact inquiry marked as reviewed.", "success")
    return redirect(url_for("admin.messages"))


@admin_bp.route("/admin/logs")
@login_required
@role_required("admin")
def logs():
    notifications = AlertNotification.query.order_by(AlertNotification.created_at.desc()).limit(50).all()
    log_path = os.path.join(current_app.config["LOG_FOLDER"], "sheguard_events.log")
    log_lines = []
    if os.path.exists(log_path):
        with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
            log_lines = fh.readlines()[-100:]
            log_lines.reverse()
    return render_template("admin/logs.html", notifications=notifications, log_lines=log_lines)


@admin_bp.route("/api/admin/analytics", methods=["GET"])
@login_required
@role_required("admin")
def api_admin_analytics():
    today = utc_now().date()
    day_labels = [(today - timedelta(days=i)).strftime("%b %d") for i in range(6, -1, -1)]
    day_keys = [(today - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    day_counts = {k: 0 for k in day_keys}

    alerts = EmergencyAlert.query.all()
    status_counter = Counter()
    for a in alerts:
        status_counter[a.status] += 1
        d_key = a.created_at.date().isoformat()
        if d_key in day_counts:
            day_counts[d_key] += 1

    active_markers = [
        a.to_dict(include_location=a.location_sharing_active)
        for a in alerts
        if a.is_open
    ]
    volunteer_markers = [
        v.to_responder_dict()
        for v in User.query.filter_by(role="volunteer", is_verified=True, is_active=True).all()
        if v.latitude is not None and v.longitude is not None
    ]

    return jsonify(
        {
            "daily_labels": day_labels,
            "daily_counts": [day_counts[k] for k in day_keys],
            "status_breakdown": {
                "ACTIVE": status_counter["ACTIVE"],
                "ACKNOWLEDGED": status_counter["ACKNOWLEDGED"],
                "DISPATCHED": status_counter["DISPATCHED"],
                "RESOLVED": status_counter["RESOLVED"],
                "CANCELLED": status_counter["CANCELLED"],
            },
            "active_alerts": active_markers,
            "volunteers": volunteer_markers,
        }
    )


@admin_bp.route("/api/admin/alert/<alert_code>/assign", methods=["POST"])
@login_required
@role_required("admin")
def api_admin_assign_volunteer(alert_code):
    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first_or_404()
    if not alert.is_open:
        return jsonify({"error": "Cannot assign a volunteer to a closed alert."}), 409

    data = request.get_json(silent=True) or {}
    volunteer_id = data.get("volunteer_id")
    volunteer = User.query.filter_by(
        id=volunteer_id, role="volunteer", is_verified=True, is_active=True
    ).first()
    if not volunteer:
        return jsonify({"error": "Verified active volunteer not found."}), 404

    alert.assigned_volunteer_id = volunteer.id
    if alert.status == "ACTIVE":
        alert.status = "DISPATCHED"
        alert.acknowledged_at = alert.acknowledged_at or utc_now()
    volunteer.volunteer_status = "busy"

    record_timeline_event(
        alert,
        current_user.id,
        current_user.full_name,
        "ADMIN_ASSIGNED",
        f"Command Center assigned responder {volunteer.full_name} ({volunteer.badge_number or 'Verified'}).",
    )
    db.session.commit()
    broadcast_alert_update(alert)
    return jsonify(
        {
            "message": f"Assigned {volunteer.full_name} to {alert.alert_code}.",
            "alert": alert.to_dict(include_location=alert.location_sharing_active, include_details=True),
        }
    )
