from datetime import timedelta

from app.extensions import db
from app.models import (
    AlertNotification,
    AlertTimelineEvent,
    EmergencyAlert,
    EmergencyContact,
    User,
    utc_now,
)


def seed_demo_data():
    """Populate initial demo accounts and historical alerts if database has no users."""
    if User.query.first() is not None:
        return

    # 1. Admin / Support Command Lead
    admin = User(
        full_name="Dr. Meera Nair",
        email="admin@sheguard.org",
        phone="+91-98100-00001",
        role="admin",
        address="SHEGUARD National Operations Center, New Delhi",
        is_active=True,
        is_verified=True,
        organization="SHEGUARD Command Center",
        badge_number="CMD-001",
        latitude=28.6139,
        longitude=77.2090,
        last_location_at=utc_now(),
    )
    admin.set_password("Admin@123")

    # 2. Normal Women Users
    woman1 = User(
        full_name="Ananya Sharma",
        email="ananya@sheguard.org",
        phone="+91-98101-22334",
        role="user",
        address="Connaught Place, New Delhi",
        blood_group="O+",
        is_active=True,
        is_verified=True,
        latitude=28.6315,
        longitude=77.2167,
        last_location_at=utc_now(),
    )
    woman1.set_password("User@123")

    woman2 = User(
        full_name="Priya Verma",
        email="priya@sheguard.org",
        phone="+91-98102-44556",
        role="user",
        address="Hauz Khas, New Delhi",
        blood_group="B+",
        is_active=True,
        is_verified=True,
        latitude=28.5494,
        longitude=77.2001,
        last_location_at=utc_now(),
    )
    woman2.set_password("User@123")

    # 3. Verified Volunteers (near New Delhi coordinates)
    vol1 = User(
        full_name="Kavita Rao",
        email="kavita.volunteer@sheguard.org",
        phone="+91-98200-11223",
        role="volunteer",
        address="Mandi House, New Delhi",
        blood_group="A+",
        is_active=True,
        is_verified=True,
        volunteer_status="available",
        service_radius_km=15.0,
        organization="Rapid Women Shield Unit",
        badge_number="VOL-104",
        latitude=28.6258,
        longitude=77.2342,
        last_location_at=utc_now(),
    )
    vol1.set_password("Volunteer@123")

    vol2 = User(
        full_name="Rohan Kapoor",
        email="rohan.volunteer@sheguard.org",
        phone="+91-98200-33445",
        role="volunteer",
        address="Karol Bagh, New Delhi",
        blood_group="AB+",
        is_active=True,
        is_verified=True,
        volunteer_status="available",
        service_radius_km=20.0,
        organization="SafeStreet Patrol",
        badge_number="VOL-209",
        latitude=28.6519,
        longitude=77.1909,
        last_location_at=utc_now(),
    )
    vol2.set_password("Volunteer@123")

    vol_pending = User(
        full_name="Sanya Malik",
        email="pending.volunteer@sheguard.org",
        phone="+91-98200-99887",
        role="volunteer",
        address="Lajpat Nagar, New Delhi",
        is_active=True,
        is_verified=False,
        volunteer_status="offline",
        service_radius_km=10.0,
        organization="Community Safety Network",
        badge_number="PEND-312",
        latitude=28.5677,
        longitude=77.2433,
        last_location_at=utc_now(),
    )
    vol_pending.set_password("Volunteer@123")

    db.session.add_all([admin, woman1, woman2, vol1, vol2, vol_pending])
    db.session.flush()

    # Emergency contacts for woman1 & woman2
    db.session.add_all([
        EmergencyContact(
            user_id=woman1.id,
            name="Rajesh Sharma",
            relationship="Father",
            phone="+91-98111-77889",
            email="rajesh.family@example.com",
            is_primary=True,
        ),
        EmergencyContact(
            user_id=woman1.id,
            name="Neha Kapoor",
            relationship="Sister",
            phone="+91-98111-99001",
            email="neha.family@example.com",
            is_primary=False,
        ),
        EmergencyContact(
            user_id=woman2.id,
            name="Sunita Verma",
            relationship="Mother",
            phone="+91-98112-55667",
            email="sunita.family@example.com",
            is_primary=True,
        ),
    ])

    # Historical closed/resolved alerts for realistic analytics & history views
    now = utc_now()
    sample_alerts = [
        EmergencyAlert(
            alert_code="SHG-DEMO-1001",
            user_id=woman1.id,
            assigned_volunteer_id=vol1.id,
            status="RESOLVED",
            severity="CRITICAL",
            note="Late night cab deviation near Barakhamba Road.",
            latitude=28.6289,
            longitude=77.2244,
            location_sharing_active=False,
            created_at=now - timedelta(days=4, hours=3),
            acknowledged_at=now - timedelta(days=4, hours=2, minutes=57),
            resolved_at=now - timedelta(days=4, hours=2, minutes=20),
        ),
        EmergencyAlert(
            alert_code="SHG-DEMO-1002",
            user_id=woman2.id,
            assigned_volunteer_id=vol2.id,
            status="RESOLVED",
            severity="HIGH",
            note="Escort requested from metro exit.",
            latitude=28.5494,
            longitude=77.2001,
            location_sharing_active=False,
            created_at=now - timedelta(days=2, hours=5),
            acknowledged_at=now - timedelta(days=2, hours=4, minutes=56),
            resolved_at=now - timedelta(days=2, hours=4, minutes=15),
        ),
        EmergencyAlert(
            alert_code="SHG-DEMO-1003",
            user_id=woman1.id,
            status="CANCELLED",
            severity="MEDIUM",
            note="Accidental tap during safety drill.",
            latitude=28.6315,
            longitude=77.2167,
            location_sharing_active=False,
            created_at=now - timedelta(days=1, hours=2),
            resolved_at=now - timedelta(days=1, hours=1, minutes=58),
        ),
    ]
    db.session.add_all(sample_alerts)
    db.session.flush()

    for alert in sample_alerts:
        db.session.add(
            AlertTimelineEvent(
                alert_id=alert.id,
                actor_id=alert.user_id,
                actor_name=alert.victim.full_name,
                event_type="SOS_TRIGGERED",
                details="SOS triggered and nearby responders alerted.",
                created_at=alert.created_at,
            )
        )
        db.session.add(
            AlertNotification(
                alert_id=alert.id,
                recipient_type="volunteer",
                recipient_name=vol1.full_name,
                recipient_target=vol1.email,
                channel="socketio",
                status="DELIVERED",
                message=f"Dispatched SOS {alert.alert_code}",
                created_at=alert.created_at,
            )
        )

    db.session.commit()
