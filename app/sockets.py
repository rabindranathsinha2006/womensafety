from flask_login import current_user
from flask_socketio import emit, join_room, leave_room

from app.extensions import db, socketio
from app.models import AlertLocationUpdate, EmergencyAlert, utc_now
from app.utils.geo import validate_coordinates
from app.utils.notifications import broadcast_alert_update
from app.utils.security import can_access_alert


@socketio.on("connect")
def handle_connect():
    if not current_user.is_authenticated:
        return False

    join_room(f"user_{current_user.id}")
    if current_user.role == "admin":
        join_room("admins")
    elif current_user.role == "volunteer" and current_user.is_verified:
        join_room("volunteers_verified")

    emit("connected", {"user_id": current_user.id, "role": current_user.role})


@socketio.on("join_alert_room")
def handle_join_alert_room(data):
    if not current_user.is_authenticated or not isinstance(data, dict):
        return
    alert_code = data.get("alert_code")
    if not alert_code:
        return
    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first()
    if alert and can_access_alert(current_user, alert):
        join_room(f"alert_{alert.alert_code}")
        emit("joined_alert_room", {"alert_code": alert.alert_code})


@socketio.on("leave_alert_room")
def handle_leave_alert_room(data):
    if not isinstance(data, dict):
        return
    alert_code = data.get("alert_code")
    if alert_code:
        leave_room(f"alert_{alert_code}")


@socketio.on("location_update")
def handle_location_update(data):
    if not current_user.is_authenticated or not isinstance(data, dict):
        return
    alert_code = data.get("alert_code")
    coords = validate_coordinates(data.get("latitude"), data.get("longitude"))
    if not alert_code or not coords:
        return

    alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first()
    if not alert or alert.user_id != current_user.id:
        return
    if not alert.is_open or not alert.location_sharing_active:
        return

    lat, lon = coords
    accuracy = data.get("accuracy_m")
    alert.latitude = lat
    alert.longitude = lon
    alert.accuracy_m = float(accuracy) if accuracy is not None else alert.accuracy_m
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
