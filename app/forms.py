from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    FloatField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional


BLOOD_GROUPS = [
    ("", "Select blood group (optional)"),
    ("A+", "A+"),
    ("A-", "A-"),
    ("B+", "B+"),
    ("B-", "B-"),
    ("AB+", "AB+"),
    ("AB-", "AB-"),
    ("O+", "O+"),
    ("O-", "O-"),
]


class LoginForm(FlaskForm):
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6, max=128)])
    remember_me = BooleanField("Keep me signed in")
    submit = SubmitField("Sign In")


class RegisterForm(FlaskForm):
    role = SelectField(
        "Account Type",
        choices=[
            ("user", "Woman / Personal Safety Account"),
            ("volunteer", "Verified Volunteer / Responder Applicant"),
        ],
        default="user",
        validators=[DataRequired()],
    )
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    phone = StringField("Phone Number", validators=[DataRequired(), Length(min=7, max=30)])
    address = StringField("Home / Primary Address", validators=[DataRequired(), Length(min=4, max=255)])
    blood_group = SelectField("Blood Group (Optional)", choices=BLOOD_GROUPS, validators=[Optional()])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )

    # Trusted emergency contact during registration
    emergency_contact_name = StringField(
        "Emergency Contact Name", validators=[Optional(), Length(max=120)]
    )
    emergency_contact_relation = StringField(
        "Relationship", validators=[Optional(), Length(max=60)]
    )
    emergency_contact_phone = StringField(
        "Emergency Contact Phone", validators=[Optional(), Length(max=30)]
    )
    emergency_contact_email = StringField(
        "Emergency Contact Email (Optional)", validators=[Optional(), Email(), Length(max=150)]
    )

    # Volunteer fields (when registering as volunteer)
    organization = StringField("Organization / Unit (Volunteers)", validators=[Optional(), Length(max=120)])
    service_radius_km = FloatField("Service Radius (km)", default=15.0, validators=[Optional()])

    submit = SubmitField("Create SHEGUARD Account")


class ProfileForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField("Phone Number", validators=[DataRequired(), Length(min=7, max=30)])
    address = StringField("Address", validators=[DataRequired(), Length(min=4, max=255)])
    blood_group = SelectField("Blood Group (Optional)", choices=BLOOD_GROUPS, validators=[Optional()])
    profile_photo = FileField(
        "Profile Photo (Optional)",
        validators=[Optional(), FileAllowed(["jpg", "jpeg", "png", "webp"], "Images only (JPG, PNG, WEBP).")],
    )
    submit = SubmitField("Save Safety Profile")


class EmergencyContactForm(FlaskForm):
    name = StringField("Contact Name", validators=[DataRequired(), Length(min=2, max=120)])
    relationship = StringField("Relationship", validators=[DataRequired(), Length(min=2, max=60)])
    phone = StringField("Phone Number", validators=[DataRequired(), Length(min=7, max=30)])
    email = StringField("Email Address (for instant email alerts)", validators=[Optional(), Email(), Length(max=150)])
    is_primary = BooleanField("Set as Primary Emergency Contact")
    submit = SubmitField("Add Trusted Contact")


class ContactUsForm(FlaskForm):
    name = StringField("Your Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    subject = StringField("Subject", validators=[DataRequired(), Length(min=3, max=180)])
    message = TextAreaField("Message", validators=[DataRequired(), Length(min=10, max=2000)])
    submit = SubmitField("Send Message")
