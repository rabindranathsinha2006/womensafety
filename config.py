import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Base configuration for SHEGUARD platform."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or "sheguard-dev-secret-key-change-in-prod"
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL"
    ) or f"sqlite:///{os.path.join(BASE_DIR, 'instance', 'sheguard.db')}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Security & session hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_DURATION = timedelta(days=7)
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024  # 4 MB max upload

    UPLOAD_FOLDER = os.path.join(BASE_DIR, "app", "static", "uploads")
    LOG_FOLDER = os.path.join(BASE_DIR, "logs")
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Emergency dispatch configuration
    DEFAULT_SEARCH_RADIUS_KM = float(os.environ.get("SHEGUARD_RADIUS_KM", "15.0"))
    DEFAULT_FALLBACK_LAT = float(os.environ.get("SHEGUARD_DEFAULT_LAT", "28.6139"))
    DEFAULT_FALLBACK_LON = float(os.environ.get("SHEGUARD_DEFAULT_LON", "77.2090"))

    # Configurable SMTP email settings (optional in dev; falls back to audit logging)
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "alerts@sheguard.local")

    # Seed demo users automatically if DB is empty
    SEED_DEMO_DATA = os.environ.get("SHEGUARD_SEED_DEMO", "true").lower() == "true"


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SEED_DEMO_DATA = False


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True


config_map = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
