import os
from flask import Blueprint, current_app, flash, redirect, render_template, send_from_directory, url_for
from flask_login import current_user

from app.extensions import db
from app.forms import ContactUsForm
from app.models import ContactMessage, EmergencyAlert, User

main_bp = Blueprint("main", __name__)


def redirect_to_role_dashboard(user):
    """Route authenticated users to their respective role dashboard."""
    if user.role == "admin":
        return redirect(url_for("admin.dashboard"))
    if user.role == "volunteer":
        return redirect(url_for("volunteer.dashboard"))
    return redirect(url_for("user.dashboard"))


@main_bp.route("/", methods=["GET", "POST"])
def landing():
    contact_form = ContactUsForm()
    if contact_form.validate_on_submit():
        msg = ContactMessage(
            name=contact_form.name.data.strip(),
            email=contact_form.email.data.strip().lower(),
            subject=contact_form.subject.data.strip(),
            message=contact_form.message.data.strip(),
        )
        db.session.add(msg)
        db.session.commit()
        flash("Thank you for reaching out. Our safety support team will respond shortly.", "success")
        return redirect(url_for("main.landing", _anchor="contact"))

    stats = {
        "verified_volunteers": User.query.filter_by(role="volunteer", is_verified=True, is_active=True).count(),
        "protected_users": User.query.filter_by(role="user", is_active=True).count(),
        "resolved_incidents": EmergencyAlert.query.filter_by(status="RESOLVED").count(),
    }
    return render_template("landing.html", contact_form=contact_form, stats=stats)


@main_bp.route("/dashboard")
def dashboard_redirect():
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login"))
    return redirect_to_role_dashboard(current_user)


@main_bp.route("/uploads/<path:filename>")
def uploaded_file(filename):
    safe_filename = os.path.basename(filename)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], safe_filename)
