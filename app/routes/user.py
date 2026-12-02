from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import EmergencyContactForm, ProfileForm
from app.models import (
    AlertLocationUpdate,
    EmergencyAlert,
    EmergencyContact,
    generate_alert_code,
    utc_now,
)
from app.utils.geo import find_nearby_volunteers, validate_coordinates
from app.utils.notifications import (
    broadcast_alert_update,
    dispatch_sos_notifications,
    record_timeline_event,
)
from app.utils.security import (
    can_access_alert,
    can_view_alert_location,
    role_required,
    save_profile_photo,
)

user_bp = Blueprint("user", __name__)


@user_bp.route("/user/dashboard")
@login_required
@role_required("user")
def dashboard():
    active_alert = (
        EmergencyAlert.query.filter(
            EmergencyAlert.user_id == current_user.id,
            EmergencyAlert.status.in_(EmergencyAlert.ACTIVE_STATUSES),
        )
        .order_by(EmergencyAlert.created_at.desc())
        .first()
    )
    contacts = current_user.emergency_contacts.order_by(EmergencyContact.is_primary.desc()).all()
    recent_alerts = (
        EmergencyAlert.query.filter_by(user_id=current_user.id)
        .order_by(EmergencyAlert.created_at.desc())
        .limit(5)
        .all()
    )
    return render_template(
        "user/dashboard.html",
        active_alert=active_alert,
        contacts=contacts,
        recent_alerts=recent_alerts,
    )


@user_bp.route("/user/profile", methods=["GET", "POST"])
@login_required
@role_required("user")
def profile():
    profile_form = ProfileForm(obj=current_user)
    contact_form = EmergencyContactForm()

    if "submit_profile" in request.form and profile_form.validate_on_submit():
        current_user.full_name = profile_form.full_name.data.strip()
        current_user.phone = profile_form.phone.data.strip()
        current_user.address = profile_form.address.data.strip()
        current_user.blood_group = profile_form.blood_group.data or None

        if profile_form.profile_photo.data:
            try:
                saved_name = save_profile_photo(profile_form.profile_photo.data)
                if saved_name:
                    current_user.profile_photo = saved_name
            except ValueError as err:
                flash(str(err), "danger")
                return redirect(url_for("user.profile"))

        db.session.commit()
        flash("Personal safety profile updated.", "success")
        return redirect(url_for("user.profile"))

    contacts = current_user.emergency_contacts.order_by(EmergencyContact.is_primary.desc()).all()
    return render_template(
        "user/profile.html",
        profile_form=profile_form,
        contact_form=contact_form,
        contacts=contacts,
    )


@user_bp.route("/user/contacts/add", methods=["POST"])
@login_required
@role_required("user")
def add_contact():
    form = EmergencyContactForm()
    if form.validate_on_submit():
        if form.is_primary.data:
            EmergencyContact.query.filter_by(user_id=current_user.id).update({"is_primary": False})
        contact = EmergencyContact(
            user_id=current_user.id,
            name=form.name.data.strip(),
            relationship=form.relationship.data.strip(),
            phone=form.phone.data.strip(),
            email=(form.email.data or "").strip().lower() or None,
            is_primary=form.is_primary.data,
        )
        db.session.add(contact)
        db.session.commit()
        flash(f"Trusted emergency contact '{contact.name}' added.", "success")
    else:
        for field, errors in form.errors.items():
            for err in errors:
                flash(f"{field}: {err}", "danger")
    return redirect(url_for("user.profile"))


@user_bp.route("/user/contacts/<int:contact_id>/delete", methods=["POST"])
@login_required
@role_required("user")
def delete_contact(contact_id):
    contact = EmergencyContact.query.filter_by(id=contact_id, user_id=current_user.id).first_or_404()
    name = contact.name
    db.session.delete(contact)
    db.session.commit()
    flash(f"Emergency contact '{name}' removed.", "info")
    return redirect(url_for("user.profile"))


@user_bp.route("/user/history")
@login_required
@role_required("user")
def history():
    alerts = (
        EmergencyAlert.query.filter_by(user_id=current_user.id)
        .order_by(EmergencyAlert.created_at.desc())
        .all()
    )
    return render_template("user/history.html", alerts=alerts)


# ---------------------------------------------------------------------------
# SOS & Location Tracking REST APIs
# ---------------------------------------------------------------------------

@user_bp.route("/api/nearby-volunteers", methods=["GET"])
@login_required
def api_nearby_volunteers():
    coords = validate_coordinates(
        request.args.get("lat", current_user.latitude or current_app.config["DEFAULT_FALLBACK_LAT"]),
        request.args.get("lon", current_user.longitude or current_app.config["DEFAULT_FALLBACK_LON"]),
    )
    if not coords:
        return jsonify({"error": "Invalid coordinates"}), 400
    lat, lon = coords
    radius = current_app.config.get("DEFAULT_SEARCH_RADIUS_KM", 15.0)
    nearby = find_nearby_volunteers(lat, lon, radius_km=radius)
    return jsonify(
        {
            "count": len(nearby),
            "radius_km": radius,
            "volunteers": [
                {
                    "id": vol.id,
                    "name": vol.full_name,
                    "organization": vol.organization or "SHEGUARD Volunteer",
                    "distance_km": round(dist, 2),
                    "latitude": vol.latitude,
                    "longitude": vol.longitude,
                }
                for vol, dist in nearby
            ],
        }
    )


@user_bp.route("/api/sos/trigger", methods=["POST"])
@login_required
@role_required("user")
def api_trigger_sos():
    data = request.get_json(silent=True) or {}
    coords = validate_coordinates(data.get("latitude"), data.get("longitude"))
    if not coords:
        return jsonify({"error": "Valid latitude and longitude are required to trigger SOS."}), 400

    lat, lon = coords
    accuracy_m = data.get("accuracy_m")
    note = (data.get("note") or "").strip()[:500] or "Emergency SOS triggered from personal dashboard."

    # Return existing active alert instead of creating duplicates if user taps twice rapidly
    existing = EmergencyAlert.query.filter(
        EmergencyAlert.user_id == current_user.id,
        EmergencyAlert.status.in_(EmergencyAlert.ACTIVE_STATUSES),
    ).first()
    if existing:
        return jsonify(
            {
                "message": "An emergency alert is already active.",
                "already_active": True,
                "alert": existing.to_dict(include_location=True, include_details=True),
            }
        ), 200

    alert = EmergencyAlert(
        alert_code=generate_alert_code(),
        user_id=current_user.id,
        status="ACTIVE",
        severity="CRITICAL",
        note=note,
        latitude=lat,
        longitude=lon,
        accuracy_m=float(accuracy_m) if accuracy_m is not None else None,
        address_hint=current_user.address,
        location_sharing_active=True,
    )
    current_user.latitude = lat
    current_user.longitude = lon
    current_user.last_location_at = utc_now()

    db.session.add(alert)
    db.session.flush()

    db.session.add(
        AlertLocationUpdate(
            alert_id=alert.id,
            latitude=lat,
            longitude=lon,
            accuracy_m=alert.accuracy_m,
        )
    )

    radius = current_app.config.get("DEFAULT_SEARCH_RADIUS_KM", 15.0)
    nearby = find_nearby_volunteers(lat, lon, radius_km=radius)

    record_timeline_event(
        alert,
        current_user.id,
        current_user.full_name,
        "SOS_TRIGGERED",
        f"Emergency SOS activated at ({lat:.5f}, {lon:.5f}). {len(nearby)} nearby verified volunteer(s) notified.",
    )
    dispatch_sos_notifications(alert, nearby)
    db.session.commit()

    return jsonify(
        {
            "message": "Emergency SOS activated! Nearby verified volunteers and trusted contacts have been alerted.",
            "already_active": False,
            "notified_volunteers_count": len(nearby),
            "notified_contacts_count": current_user.emergency_contacts.count(),
            "alert": alert.to_dict(include_location=True, include_details=True),
        }
    ), 201


@user_bp.route("/api/sos/<alert_code>/location", methods=["POST"])
@login_required
def api_update_sos_location(alert_code):
    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first_or_404()
    if alert.user_id != current_user.id:
        return jsonify({"error": "Only the alert owner can stream location updates."}), 403
    if not alert.is_open or not alert.location_sharing_active:
        return jsonify({"error": "Location sharing is stopped because the incident is closed."}), 409

    data = request.get_json(silent=True) or {}
    coords = validate_coordinates(data.get("latitude"), data.get("longitude"))
    if not coords:
        return jsonify({"error": "Invalid GPS coordinates."}), 400

    lat, lon = coords
    accuracy_m = data.get("accuracy_m")
    alert.latitude = lat
    alert.longitude = lon
    if accuracy_m is not None:
        alert.accuracy_m = float(accuracy_m)
    alert.updated_at = utc_now()

    current_user.latitude = lat
    current_user.longitude = lon
    current_user.last_location_at = utc_now()

    db.session.add(
        AlertLocationUpdate(
            alert_id=alert.id,
            latitude=lat,
            longitude=lon,
            accuracy_m=alert.accuracy_m,
        )
    )
    db.session.commit()
    broadcast_alert_update(alert, event_name="sos_location_updated")

    return jsonify(
        {
            "message": "Live location updated.",
            "latitude": lat,
            "longitude": lon,
            "updated_at": alert.updated_at.isoformat() + "Z",
        }
    )


@user_bp.route("/api/sos/<alert_code>/note", methods=["POST"])
@login_required
def api_update_sos_note(alert_code):
    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first_or_404()
    if alert.user_id != current_user.id:
        return jsonify({"error": "Unauthorized."}), 403
    if not alert.is_open:
        return jsonify({"error": "Cannot update a closed alert."}), 409

    data = request.get_json(silent=True) or {}
    note = (data.get("note") or "").strip()[:500]
    if not note:
        return jsonify({"error": "Note cannot be empty."}), 400

    alert.note = note
    record_timeline_event(alert, current_user.id, current_user.full_name, "NOTE_UPDATED", note)
    db.session.commit()
    broadcast_alert_update(alert)
    return jsonify({"message": "Emergency note updated.", "alert": alert.to_dict(include_location=True, include_details=True)})


@user_bp.route("/api/sos/<alert_code>/cancel", methods=["POST"])
@login_required
def api_cancel_sos(alert_code):
    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first_or_404()
    if alert.user_id != current_user.id and current_user.role != "admin":
        return jsonify({"error": "Unauthorized."}), 403
    if not alert.is_open:
        return jsonify({"error": "Alert is already closed."}), 409

    if alert.assigned_volunteer and alert.assigned_volunteer.volunteer_status == "busy":
        alert.assigned_volunteer.volunteer_status = "available"

    alert.stop_location_sharing("CANCELLED")
    record_timeline_event(
        alert,
        current_user.id,
        current_user.full_name,
        "SOS_CANCELLED",
        "Emergency alert cancelled and live location sharing stopped.",
    )
    db.session.commit()
    broadcast_alert_update(alert, event_name="sos_alert_closed")
    return jsonify(
        {
            "message": "Emergency alert cancelled and location sharing stopped.",
            "alert": alert.to_dict(include_location=False, include_details=True),
        }
    )


@user_bp.route("/api/sos/<alert_code>/resolve", methods=["POST"])
@login_required
def api_resolve_sos(alert_code):
    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first_or_404()
    if not can_access_alert(current_user, alert):
        return jsonify({"error": "Unauthorized."}), 403
    if not alert.is_open:
        return jsonify({"error": "Alert is already closed."}), 409

    if alert.assigned_volunteer and alert.assigned_volunteer.volunteer_status == "busy":
        alert.assigned_volunteer.volunteer_status = "available"

    alert.stop_location_sharing("RESOLVED")
    record_timeline_event(
        alert,
        current_user.id,
        current_user.full_name,
        "SOS_RESOLVED",
        "Incident marked safe/resolved. Live location sharing terminated.",
    )
    db.session.commit()
    broadcast_alert_update(alert, event_name="sos_alert_closed")
    return jsonify(
        {
            "message": "Incident marked resolved and live location sharing stopped.",
            "alert": alert.to_dict(include_location=False, include_details=True),
        }
    )


@user_bp.route("/api/sos/<alert_code>/status", methods=["GET"])
@login_required
def api_sos_status(alert_code):
    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first_or_404()
    if not can_access_alert(current_user, alert):
        return jsonify({"error": "Unauthorized to view this alert."}), 403

    include_location = can_view_alert_location(current_user, alert)
    return jsonify({"alert": alert.to_dict(include_location=include_location, include_details=True)})
