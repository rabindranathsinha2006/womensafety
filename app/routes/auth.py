from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms import LoginForm, RegisterForm
from app.models import EmergencyContact, User
from app.routes.main import redirect_to_role_dashboard
from app.utils.notifications import log_emergency_event
from app.utils.security import is_safe_redirect_url

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect_to_role_dashboard(current_user)

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user is None or not user.check_password(form.password.data):
            flash("Invalid email or password. Please check your credentials.", "danger")
            return render_template("auth/login.html", form=form)

        if not user.is_active:
            flash("This account has been deactivated. Contact SHEGUARD support.", "danger")
            return render_template("auth/login.html", form=form)

        login_user(user, remember=form.remember_me.data)
        log_emergency_event(f"USER_LOGIN role={user.role} email={user.email}")
        flash(f"Welcome back, {user.full_name}.", "success")

        next_page = request.args.get("next")
        if next_page and is_safe_redirect_url(next_page):
            return redirect(next_page)
        return redirect_to_role_dashboard(user)

    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect_to_role_dashboard(current_user)

    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            flash("An account with this email address already exists.", "warning")
            return render_template("auth/register.html", form=form)

        selected_role = form.role.data if form.role.data in ("user", "volunteer") else "user"
        user = User(
            full_name=form.full_name.data.strip(),
            email=email,
            phone=form.phone.data.strip(),
            address=form.address.data.strip(),
            blood_group=form.blood_group.data or None,
            role=selected_role,
            is_active=True,
            is_verified=(selected_role == "user"),
            volunteer_status="offline",
            organization=(form.organization.data.strip() if form.organization.data else None),
            service_radius_km=form.service_radius_km.data or 15.0,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()

        # Optional initial emergency contact
        ec_name = (form.emergency_contact_name.data or "").strip()
        ec_phone = (form.emergency_contact_phone.data or "").strip()
        if ec_name and ec_phone:
            ec = EmergencyContact(
                user_id=user.id,
                name=ec_name,
                relationship=(form.emergency_contact_relation.data or "Family").strip(),
                phone=ec_phone,
                email=(form.emergency_contact_email.data or "").strip().lower() or None,
                is_primary=True,
            )
            db.session.add(ec)

        db.session.commit()
        log_emergency_event(f"USER_REGISTERED role={user.role} email={user.email}")

        login_user(user)
        if selected_role == "volunteer":
            flash(
                "Volunteer account created! An administrator will verify your credentials before you receive live SOS dispatches.",
                "info",
            )
        else:
            flash("Your SHEGUARD personal safety account is active.", "success")
        return redirect_to_role_dashboard(user)

    return render_template("auth/register.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    log_emergency_event(f"USER_LOGOUT role={current_user.role} email={current_user.email}")
    logout_user()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("main.landing"))
