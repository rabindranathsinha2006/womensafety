import logging
import os
import smtplib
from email.message import EmailMessage
from logging.handlers import RotatingFileHandler

from flask import current_app

from app.extensions import db, socketio
from app.models import AlertNotification, AlertTimelineEvent


def setup_emergency_logger(app):
    """Configure dedicated rotating file logger for emergency events."""
    os.makedirs(app.config["LOG_FOLDER"], exist_ok=True)
    log_path = os.path.join(app.config["LOG_FOLDER"], "sheguard_events.log")

    logger = logging.getLogger("sheguard.emergency")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler = RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)
    return logger


def log_emergency_event(message: str, level: str = "info"):
    """Write a structured message to the emergency event logger."""
    logger = logging.getLogger("sheguard.emergency")
    getattr(logger, level, logger.info)(message)


def record_timeline_event(alert, actor_id, actor_name: str, event_type: str, details: str):
    """Persist an immutable timeline event for an emergency alert."""
    event = AlertTimelineEvent(
        alert_id=alert.id,
        actor_id=actor_id,
        actor_name=actor_name,
        event_type=event_type,
        details=details,
    )
    db.session.add(event)
    log_emergency_event(f"[{alert.alert_code}] {event_type} by {actor_name}: {details}")
    return event


def send_email_notification(to_email: str, subject: str, body: str) -> tuple[bool, str]:
    """Send an email via configured SMTP server, or record simulation in audit log."""
    mail_server = current_app.config.get("MAIL_SERVER")
    mail_user = current_app.config.get("MAIL_USERNAME")
    mail_pass = current_app.config.get("MAIL_PASSWORD")
    sender = current_app.config.get("MAIL_DEFAULT_SENDER", "alerts@sheguard.local")

    if not mail_server:
        log_emergency_event(f"EMAIL_SIMULATED to={to_email} subject='{subject}'")
        return False, "LOGGED"

    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = to_email
        msg.set_content(body)

        with smtplib.SMTP(mail_server, current_app.config.get("MAIL_PORT", 587), timeout=8) as server:
            if current_app.config.get("MAIL_USE_TLS", True):
                server.starttls()
            if mail_user and mail_pass:
                server.login(mail_user, mail_pass)
            server.send_message(msg)
        log_emergency_event(f"EMAIL_SENT to={to_email} subject='{subject}'")
        return True, "SENT"
    except Exception as exc:
        log_emergency_event(f"EMAIL_FAILED to={to_email} error={exc}", level="warning")
        return False, "FAILED"


def dispatch_sos_notifications(alert, nearby_volunteers):
    """Notify nearby verified volunteers, trusted emergency contacts, and support admins."""
    victim = alert.victim
    maps_link = f"https://www.openstreetmap.org/?mlat={alert.latitude}&mlon={alert.longitude}#map=16/{alert.latitude}/{alert.longitude}"

    # 1. Notify nearby verified volunteers via SocketIO + notification record
    for volunteer, distance_km in nearby_volunteers:
        msg_text = (
            f"SOS {alert.alert_code}: {victim.full_name} needs immediate assistance "
            f"({distance_km:.2f} km away)."
        )
        notif = AlertNotification(
            alert_id=alert.id,
            recipient_type="volunteer",
            recipient_name=volunteer.full_name,
            recipient_target=volunteer.email,
            channel="socketio",
            status="DELIVERED",
            message=msg_text,
        )
        db.session.add(notif)

        if volunteer.email:
            send_email_notification(
                volunteer.email,
                f"[SHEGUARD SOS] Immediate Alert {alert.alert_code}",
                f"{msg_text}\nLocation: {maps_link}\nLog in to your Responder Dashboard to accept.",
            )

        socketio.emit(
            "sos_alert_new",
            {
                "alert": alert.to_dict(include_location=True),
                "distance_km": round(distance_km, 2),
            },
            room=f"user_{volunteer.id}",
        )

    # 2. Notify trusted emergency contacts
    contacts = victim.emergency_contacts.all()
    for contact in contacts:
        msg_text = (
            f"EMERGENCY ALERT ({alert.alert_code}): {victim.full_name} triggered an SOS at "
            f"({alert.latitude:.5f}, {alert.longitude:.5f}). Map: {maps_link}"
        )
        channel = "email" if contact.email else "audit_log"
        status = "LOGGED"
        if contact.email:
            _, status = send_email_notification(
                contact.email,
                f"[URGENT] SHEGUARD SOS from {victim.full_name} ({alert.alert_code})",
                f"Dear {contact.name},\n\n{msg_text}\n\n"
                f"Phone: {victim.phone}\n"
                f"Nearby verified volunteers and support teams have been alerted.\n"
                f"- SHEGUARD Emergency Platform",
            )
        db.session.add(
            AlertNotification(
                alert_id=alert.id,
                recipient_type="contact",
                recipient_name=contact.name,
                recipient_target=contact.email or contact.phone,
                channel=channel,
                status=status,
                message=msg_text,
            )
        )

    # 3. Broadcast to support/admin room and general volunteer responders room
    db.session.add(
        AlertNotification(
            alert_id=alert.id,
            recipient_type="support",
            recipient_name="SHEGUARD Command Center",
            recipient_target="admin_room",
            channel="socketio",
            status="DELIVERED",
            message=f"Active SOS {alert.alert_code} triggered by {victim.full_name}",
        )
    )

    payload = {"alert": alert.to_dict(include_location=True)}
    socketio.emit("sos_alert_new", payload, room="admins")
    socketio.emit("sos_alert_new", payload, room="volunteers_verified")


def broadcast_alert_update(alert, event_name: str = "sos_alert_updated"):
    """Emit status/location updates to authorized rooms only."""
    include_loc = bool(alert.location_sharing_active)
    payload = {"alert": alert.to_dict(include_location=include_loc, include_details=True)}
    socketio.emit(event_name, payload, room=f"alert_{alert.alert_code}")
    socketio.emit(event_name, payload, room=f"user_{alert.user_id}")
    socketio.emit(event_name, payload, room="admins")
    socketio.emit(event_name, payload, room="volunteers_verified")
