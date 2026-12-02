import os
import uuid
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import abort, current_app, request
from flask_login import current_user
from PIL import Image, ImageOps


def role_required(*roles):
    """Restrict route access to authenticated users with one of the specified roles."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in roles:
                abort(403)
            if not current_user.is_active:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def is_safe_redirect_url(target: str) -> bool:
    """Prevent open redirect attacks on login redirects."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def can_access_alert(user, alert) -> bool:
    """Check whether a user is authorized to view an emergency alert."""
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.role == "admin":
        return True
    if alert.user_id == user.id:
        return True
    if user.role == "volunteer" and user.is_verified:
        if alert.assigned_volunteer_id == user.id:
            return True
        if alert.is_open:
            return True
    return False


def can_view_alert_location(user, alert) -> bool:
    """Determine if a user may see live shared coordinates for an alert.

    Location sharing stops immediately when an incident is closed or cancelled.
    """
    if not can_access_alert(user, alert):
        return False
    if not alert.location_sharing_active or not alert.is_open:
        return False
    return True


def save_profile_photo(file_storage) -> str | None:
    """Validate, strip EXIF metadata, resize, and securely save an uploaded profile image."""
    if not file_storage or not file_storage.filename:
        return None

    filename = file_storage.filename
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in current_app.config["ALLOWED_EXTENSIONS"]:
        raise ValueError("Unsupported image format. Please upload PNG, JPG, JPEG, or WEBP.")

    try:
        file_storage.stream.seek(0)
        img = Image.open(file_storage.stream)
        img.verify()
        file_storage.stream.seek(0)
        img = Image.open(file_storage.stream)
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        img.thumbnail((512, 512))
    except Exception as exc:
        raise ValueError("Uploaded file is not a valid image.") from exc

    os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}.jpg"
    dest_path = os.path.join(current_app.config["UPLOAD_FOLDER"], safe_name)

    if img.mode == "RGBA":
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.split()[3])
        img = background

    # Saving fresh JPEG automatically strips GPS/EXIF metadata for user privacy
    img.save(dest_path, format="JPEG", quality=88, optimize=True)
    return safe_name
