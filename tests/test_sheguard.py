import io
import pytest
from PIL import Image

from app import create_app
from app.extensions import db
from app.models import AlertNotification, ContactMessage, EmergencyAlert, EmergencyContact, User
from app.utils.geo import calculate_distance_km, find_nearby_volunteers, haversine_km


@pytest.fixture
def app(tmp_path):
    app = create_app("testing")
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    app.config["LOG_FOLDER"] = str(tmp_path / "logs")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _create_user(email, role="user", is_verified=True, status="offline", lat=None, lon=None):
    user = User(
        full_name=f"Test {role.title()}",
        email=email,
        phone="+91-98000-00001",
        address="Connaught Place, New Delhi",
        blood_group="O+",
        role=role,
        is_active=True,
        is_verified=is_verified,
        volunteer_status=status,
        latitude=lat,
        longitude=lon,
        service_radius_km=15.0,
    )
    user.set_password("StrongPass123!")
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, email, password="StrongPass123!"):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


def test_landing_and_contact_form(client, app):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"SHEGUARD" in resp.data
    assert b"Your Safety, Our Priority" in resp.data

    post_resp = client.post(
        "/",
        data={
            "name": "Riya Sen",
            "email": "riya@example.com",
            "subject": "Volunteer Program",
            "message": "I would like to join as a verified community responder.",
        },
        follow_redirects=True,
    )
    assert post_resp.status_code == 200
    with app.app_context():
        msg = ContactMessage.query.filter_by(email="riya@example.com").first()
        assert msg is not None
        assert msg.status == "NEW"


def test_registration_with_emergency_contact_and_rbac(client, app):
    resp = client.post(
        "/register",
        data={
            "role": "user",
            "full_name": "Nisha Patel",
            "email": "nisha@example.com",
            "phone": "+91-99111-22334",
            "address": "Saket, New Delhi",
            "blood_group": "A+",
            "password": "Password123",
            "confirm_password": "Password123",
            "emergency_contact_name": "Kiran Patel",
            "emergency_contact_relation": "Mother",
            "emergency_contact_phone": "+91-99111-00000",
            "emergency_contact_email": "kiran@example.com",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "/user/dashboard" in resp.location

    with app.app_context():
        u = User.query.filter_by(email="nisha@example.com").first()
        assert u is not None
        assert u.emergency_contacts.count() == 1

    # User should not access volunteer or admin dashboards
    assert client.get("/volunteer/dashboard").status_code == 403
    assert client.get("/admin/dashboard").status_code == 403


def test_geo_distance_and_nearby_volunteer_matching(app):
    d_geo = calculate_distance_km(28.6139, 77.2090, 28.6258, 77.2342)
    d_hav = haversine_km(28.6139, 77.2090, 28.6258, 77.2342)
    assert 2.0 < d_geo < 3.5
    assert abs(d_geo - d_hav) < 0.2

    with app.app_context():
        v_near = _create_user("near@vol.org", role="volunteer", is_verified=True, status="available", lat=28.6200, lon=77.2150)
        v_far = _create_user("far@vol.org", role="volunteer", is_verified=True, status="available", lat=28.6519, lon=77.1909)
        _create_user("unverified@vol.org", role="volunteer", is_verified=False, status="available", lat=28.6140, lon=77.2095)
        _create_user("offline@vol.org", role="volunteer", is_verified=True, status="offline", lat=28.6140, lon=77.2095)

        nearby = find_nearby_volunteers(28.6139, 77.2090, radius_km=15.0)
        ids = [v.id for v, _ in nearby]
        assert ids == [v_near.id, v_far.id]


def test_sos_trigger_live_tracking_and_stop_on_close(client, app):
    with app.app_context():
        woman = _create_user("woman@test.org", role="user", lat=28.6139, lon=77.2090)
        other_woman = _create_user("other@test.org", role="user")
        vol = _create_user("vol@test.org", role="volunteer", is_verified=True, status="available", lat=28.6200, lon=77.2150)
        db.session.add(
            EmergencyContact(
                user_id=woman.id,
                name="Trusted Father",
                relationship="Father",
                phone="+91-99000-11223",
                email="father@test.org",
                is_primary=True,
            )
        )
        db.session.commit()
        vol_id = vol.id

    _login(client, "woman@test.org")
    sos_resp = client.post(
        "/api/sos/trigger",
        json={"latitude": 28.6139, "longitude": 77.2090, "accuracy_m": 12, "note": "Need help near Gate 1"},
    )
    assert sos_resp.status_code == 201
    sos_data = sos_resp.get_json()
    alert_code = sos_data["alert"]["alert_code"]
    assert alert_code.startswith("SHG-")
    assert sos_data["notified_volunteers_count"] == 1
    assert sos_data["notified_contacts_count"] == 1
    assert sos_data["alert"]["location_sharing_active"] is True

    # Live location update works while active
    loc_resp = client.post(
        f"/api/sos/{alert_code}/location",
        json={"latitude": 28.6155, "longitude": 77.2105, "accuracy_m": 8},
    )
    assert loc_resp.status_code == 200

    # Unrelated user cannot view alert status or coordinates
    client.post("/logout")
    _login(client, "other@test.org")
    assert client.get(f"/api/sos/{alert_code}/status").status_code == 403

    # Verified volunteer can view live coordinates while active & respond
    client.post("/logout")
    _login(client, "vol@test.org")
    status_resp = client.get(f"/api/sos/{alert_code}/status")
    assert status_resp.status_code == 200
    assert status_resp.get_json()["alert"]["latitude"] == pytest.approx(28.6155)

    ack_resp = client.post(f"/api/volunteer/alert/{alert_code}/respond", json={"action": "ACKNOWLEDGE"})
    assert ack_resp.status_code == 200
    assert ack_resp.get_json()["alert"]["status"] == "ACKNOWLEDGED"

    # Owner resolves / marks safe -> stops location sharing immediately
    client.post("/logout")
    _login(client, "woman@test.org")
    resolve_resp = client.post(f"/api/sos/{alert_code}/resolve", json={})
    assert resolve_resp.status_code == 200
    assert resolve_resp.get_json()["alert"]["location_sharing_active"] is False

    # Further location updates rejected
    blocked_loc = client.post(
        f"/api/sos/{alert_code}/location",
        json={"latitude": 28.6200, "longitude": 77.2200},
    )
    assert blocked_loc.status_code == 409

    # Volunteer status lookup no longer exposes live coordinates once closed
    client.post("/logout")
    _login(client, "vol@test.org")
    closed_status = client.get(f"/api/sos/{alert_code}/status")
    assert closed_status.status_code == 200
    assert "latitude" not in closed_status.get_json()["alert"]

    with app.app_context():
        alert = EmergencyAlert.query.filter_by(alert_code=alert_code).first()
        assert alert.assigned_volunteer_id == vol_id
        assert alert.status == "RESOLVED"
        assert AlertNotification.query.filter_by(alert_id=alert.id).count() >= 2


def test_admin_verification_assignment_and_analytics(client, app):
    with app.app_context():
        _create_user("admin@test.org", role="admin", is_verified=True)
        woman = _create_user("u1@test.org", role="user", lat=28.61, lon=77.20)
        vol = _create_user("v1@test.org", role="volunteer", is_verified=False, status="available", lat=28.62, lon=77.21)
        alert = EmergencyAlert(
            alert_code="SHG-ADMIN-01",
            user_id=woman.id,
            status="ACTIVE",
            latitude=28.61,
            longitude=77.20,
            location_sharing_active=True,
        )
        db.session.add(alert)
        db.session.commit()
        vol_id = vol.id

    _login(client, "admin@test.org")

    # Verify volunteer via admin endpoint
    v_resp = client.post(f"/admin/volunteers/{vol_id}/toggle-verify", follow_redirects=True)
    assert v_resp.status_code == 200
    with app.app_context():
        assert db.session.get(User, vol_id).is_verified is True

    # Assign volunteer manually
    assign_resp = client.post("/api/admin/alert/SHG-ADMIN-01/assign", json={"volunteer_id": vol_id})
    assert assign_resp.status_code == 200
    assert assign_resp.get_json()["alert"]["status"] == "DISPATCHED"

    # Analytics endpoint
    analytics = client.get("/api/admin/analytics")
    assert analytics.status_code == 200
    payload = analytics.get_json()
    assert len(payload["daily_labels"]) == 7
    assert payload["status_breakdown"]["DISPATCHED"] >= 1


def test_profile_photo_upload_validation(client, app):
    with app.app_context():
        _create_user("photo@test.org", role="user")
    _login(client, "photo@test.org")

    img_bytes = io.BytesIO()
    Image.new("RGB", (120, 120), color=(120, 40, 200)).save(img_bytes, format="PNG")
    img_bytes.seek(0)

    resp = client.post(
        "/user/profile",
        data={
            "submit_profile": "1",
            "full_name": "Photo User",
            "phone": "+91-98000-00001",
            "address": "Delhi",
            "blood_group": "B+",
            "profile_photo": (img_bytes, "avatar.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with app.app_context():
        user = User.query.filter_by(email="photo@test.org").first()
        assert user.profile_photo is not None
        assert user.profile_photo.endswith(".jpg")
