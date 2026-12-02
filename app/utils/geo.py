import math
from geopy.distance import geodesic

from app.models import User


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometers using the Haversine formula."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return earth_radius_km * c


def calculate_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate accurate geodesic distance via Geopy, falling back to Haversine."""
    try:
        return float(geodesic((lat1, lon1), (lat2, lon2)).kilometers)
    except Exception:
        return haversine_km(lat1, lon1, lat2, lon2)


def find_nearby_volunteers(latitude: float, longitude: float, radius_km: float = 15.0):
    """Return verified, active, available volunteers sorted by proximity."""
    candidates = User.query.filter(
        User.role == "volunteer",
        User.is_active.is_(True),
        User.is_verified.is_(True),
        User.volunteer_status == "available",
        User.latitude.isnot(None),
        User.longitude.isnot(None),
    ).all()

    matched = []
    for volunteer in candidates:
        dist = calculate_distance_km(latitude, longitude, volunteer.latitude, volunteer.longitude)
        effective_radius = max(radius_km, volunteer.service_radius_km or radius_km)
        if dist <= effective_radius:
            matched.append((volunteer, dist))

    matched.sort(key=lambda pair: pair[1])
    return matched


def validate_coordinates(latitude, longitude):
    """Validate latitude/longitude float ranges."""
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (TypeError, ValueError):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return lat, lon
