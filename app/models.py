from datetime import datetime, timezone
import uuid
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


def utc_now():
    """Return current UTC timestamp without tzinfo for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def generate_alert_code():
    """Generate a unique human-readable emergency alert ID (e.g., SHG-20261201-A1B2C3)."""
    date_part = utc_now().strftime("%Y%m%d")
    rand_part = uuid.uuid4().hex[:6].upper()
    return f"SHG-{date_part}-{rand_part}"


class User(UserMixin, db.Model):
    """Represents a platform user: normal woman user, verified volunteer, or admin."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user", index=True)  # user | volunteer | admin

    address = db.Column(db.String(255), nullable=False, default="")
    blood_group = db.Column(db.String(10), nullable=True)
    profile_photo = db.Column(db.String(255), nullable=True)

    # Location & responder fields
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    last_location_at = db.Column(db.DateTime, nullable=True)

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_verified = db.Column(db.Boolean, default=False, nullable=False)  # True for verified volunteers/admins
    volunteer_status = db.Column(db.String(20), default="offline", nullable=False)  # available | busy | offline
    service_radius_km = db.Column(db.Float, default=15.0, nullable=False)
    organization = db.Column(db.String(120), nullable=True)
    badge_number = db.Column(db.String(50), nullable=True)

    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    emergency_contacts = db.relationship(
        "EmergencyContact",
        backref="owner",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    alerts = db.relationship(
        "EmergencyAlert",
        foreign_keys="EmergencyAlert.user_id",
        backref="victim",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    assigned_alerts = db.relationship(
        "EmergencyAlert",
        foreign_keys="EmergencyAlert.assigned_volunteer_id",
        backref="assigned_volunteer",
        lazy="dynamic",
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_volunteer(self) -> bool:
        return self.role == "volunteer"

    @property
    def initials(self) -> str:
        parts = [p[0].upper() for p in self.full_name.split() if p]
        return "".join(parts[:2]) or "SG"

    def to_responder_dict(self, distance_km=None):
        return {
            "id": self.id,
            "full_name": self.full_name,
            "phone": self.phone,
            "organization": self.organization or "SHEGUARD Responder",
            "badge_number": self.badge_number,
            "volunteer_status": self.volunteer_status,
            "is_verified": self.is_verified,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "distance_km": round(distance_km, 2) if distance_km is not None else None,
        }


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class EmergencyContact(db.Model):
    """Trusted emergency contact configured by a user."""

    __tablename__ = "emergency_contacts"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    relationship = db.Column(db.String(60), nullable=False, default="Family")
    phone = db.Column(db.String(30), nullable=False)
    email = db.Column(db.String(150), nullable=True)
    is_primary = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "relationship": self.relationship,
            "phone": self.phone,
            "email": self.email,
            "is_primary": self.is_primary,
        }


class EmergencyAlert(db.Model):
    """Core SOS emergency alert record."""

    __tablename__ = "emergency_alerts"

    ACTIVE_STATUSES = ("ACTIVE", "ACKNOWLEDGED", "DISPATCHED")
    CLOSED_STATUSES = ("RESOLVED", "CANCELLED")

    id = db.Column(db.Integer, primary_key=True)
    alert_code = db.Column(db.String(32), unique=True, nullable=False, default=generate_alert_code, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    assigned_volunteer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)

    status = db.Column(db.String(20), nullable=False, default="ACTIVE", index=True)
    severity = db.Column(db.String(20), nullable=False, default="CRITICAL")
    note = db.Column(db.String(500), nullable=True)

    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    accuracy_m = db.Column(db.Float, nullable=True)
    address_hint = db.Column(db.String(255), nullable=True)
    location_sharing_active = db.Column(db.Boolean, default=True, nullable=False)

    created_at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)
    acknowledged_at = db.Column(db.DateTime, nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    location_updates = db.relationship(
        "AlertLocationUpdate",
        backref="alert",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="AlertLocationUpdate.recorded_at.asc()",
    )
    notifications = db.relationship(
        "AlertNotification",
        backref="alert",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="AlertNotification.created_at.desc()",
    )
    timeline_events = db.relationship(
        "AlertTimelineEvent",
        backref="alert",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="AlertTimelineEvent.created_at.desc()",
    )

    @property
    def is_open(self) -> bool:
        return self.status in self.ACTIVE_STATUSES

    def stop_location_sharing(self, final_status: str) -> None:
        self.status = final_status
        self.location_sharing_active = False
        self.resolved_at = utc_now()

    def to_dict(self, include_location=True, include_details=False):
        data = {
            "id": self.id,
            "alert_code": self.alert_code,
            "status": self.status,
            "severity": self.severity,
            "note": self.note,
            "is_open": self.is_open,
            "location_sharing_active": self.location_sharing_active,
            "created_at": self.created_at.isoformat() + "Z",
            "acknowledged_at": self.acknowledged_at.isoformat() + "Z" if self.acknowledged_at else None,
            "resolved_at": self.resolved_at.isoformat() + "Z" if self.resolved_at else None,
            "updated_at": self.updated_at.isoformat() + "Z" if self.updated_at else None,
            "victim": {
                "id": self.victim.id,
                "full_name": self.victim.full_name,
                "phone": self.victim.phone,
                "address": self.victim.address,
                "blood_group": self.victim.blood_group or "Not specified",
            },
            "assigned_volunteer": (
                self.assigned_volunteer.to_responder_dict() if self.assigned_volunteer else None
            ),
        }
        if include_location:
            data["latitude"] = self.latitude
            data["longitude"] = self.longitude
            data["accuracy_m"] = self.accuracy_m
            data["address_hint"] = self.address_hint
        if include_details:
            data["timeline"] = [ev.to_dict() for ev in self.timeline_events.limit(20).all()]
            data["notifications"] = [n.to_dict() for n in self.notifications.limit(20).all()]
            if include_location and self.location_sharing_active:
                data["trail"] = [
                    {"lat": u.latitude, "lon": u.longitude, "at": u.recorded_at.isoformat() + "Z"}
                    for u in self.location_updates.limit(100).all()
                ]
            else:
                data["trail"] = []
            data["emergency_contacts"] = [c.to_dict() for c in self.victim.emergency_contacts.all()]
        return data


class AlertLocationUpdate(db.Model):
    """Stores breadcrumb coordinates while emergency location sharing is active."""

    __tablename__ = "alert_location_updates"

    id = db.Column(db.Integer, primary_key=True)
    alert_id = db.Column(db.Integer, db.ForeignKey("emergency_alerts.id"), nullable=False, index=True)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    accuracy_m = db.Column(db.Float, nullable=True)
    recorded_at = db.Column(db.DateTime, default=utc_now, nullable=False)


class AlertNotification(db.Model):
    """Audit log of notifications sent to volunteers, contacts, and support teams."""

    __tablename__ = "alert_notifications"

    id = db.Column(db.Integer, primary_key=True)
    alert_id = db.Column(db.Integer, db.ForeignKey("emergency_alerts.id"), nullable=False, index=True)
    recipient_type = db.Column(db.String(30), nullable=False)  # volunteer | contact | support
    recipient_name = db.Column(db.String(120), nullable=False)
    recipient_target = db.Column(db.String(150), nullable=False)
    channel = db.Column(db.String(30), nullable=False)  # socketio | email | audit_log
    status = db.Column(db.String(20), nullable=False, default="SENT")
    message = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "recipient_type": self.recipient_type,
            "recipient_name": self.recipient_name,
            "recipient_target": self.recipient_target,
            "channel": self.channel,
            "status": self.status,
            "message": self.message,
            "created_at": self.created_at.isoformat() + "Z",
        }


class AlertTimelineEvent(db.Model):
    """Immutable audit trail of actions on an emergency alert."""

    __tablename__ = "alert_timeline_events"

    id = db.Column(db.Integer, primary_key=True)
    alert_id = db.Column(db.Integer, db.ForeignKey("emergency_alerts.id"), nullable=False, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    actor_name = db.Column(db.String(120), nullable=False)
    event_type = db.Column(db.String(50), nullable=False)
    details = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "actor_name": self.actor_name,
            "event_type": self.event_type,
            "details": self.details,
            "created_at": self.created_at.isoformat() + "Z",
        }


class ContactMessage(db.Model):
    """Messages submitted through the landing page Contact section."""

    __tablename__ = "contact_messages"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    subject = db.Column(db.String(180), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="NEW")
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
