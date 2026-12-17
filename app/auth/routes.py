import hashlib
import hmac

import ssl

import smtplib

from email.message import EmailMessage

from itsdangerous import (
    URLSafeTimedSerializer,
    BadSignature,
    SignatureExpired
)

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    current_app
)

from flask_login import (
    login_user,
    logout_user,
    login_required,
    current_user
)

from app.extensions import db
from app.models import User

auth = Blueprint("auth", __name__)

# ============================================================
# PASSWORD RESET TOKEN
# ============================================================

def generate_reset_token(user):

    secret = current_app.config["SECRET_KEY"]

    password_fingerprint = hmac.new(
        secret.encode(),
        user.password_hash.encode(),
        hashlib.sha256
    ).hexdigest()

    serializer = URLSafeTimedSerializer(secret)

    return serializer.dumps(
        {
            "user_id": user.id,
            "password_fingerprint": password_fingerprint
        },
        salt="ahotee-password-reset"
    )


def verify_reset_token(token):

    secret = current_app.config["SECRET_KEY"]

    serializer = URLSafeTimedSerializer(secret)

    try:
        data = serializer.loads(
            token,
            salt="ahotee-password-reset",
            max_age=1800
        )

        user = db.session.get(User, data["user_id"])

        if not user:
            return None

        current_fingerprint = hmac.new(
            secret.encode(),
            user.password_hash.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(
            current_fingerprint,
            data["password_fingerprint"]
        ):
            return None

        return user

    except (BadSignature, SignatureExpired, KeyError, TypeError):
        return None

# ============================================================
# SEND PASSWORD RESET EMAIL
# ============================================================

def send_password_reset_email(user):

    mail_server = current_app.config.get("MAIL_SERVER")
    mail_port = current_app.config.get("MAIL_PORT")
    mail_username = current_app.config.get("MAIL_USERNAME")
    mail_password = current_app.config.get("MAIL_PASSWORD")
    sender = current_app.config.get("MAIL_DEFAULT_SENDER")

    if not all([
        mail_server,
        mail_port,
        mail_username,
        mail_password,
        sender
    ]):
        raise RuntimeError("Password reset email settings are incomplete.")

    token = generate_reset_token(user)

    reset_url = url_for(
        "auth.reset_password",
        token=token,
        _external=True
    )

    message = EmailMessage()

    message["Subject"] = "AHOTEƐ - Password Reset"
    message["From"] = sender
    message["To"] = user.email

    message.set_content(f"""
Hello {user.full_name},

We received a request to reset your AHOTEƐ account password.

Click the link below to create a new password:

{reset_url}

This link expires in 30 minutes.

If you did not request a password reset, you can ignore this email.

Thank you,
AHOTEƐ Waste Management Team
""")

    with smtplib.SMTP(
        mail_server,
        mail_port,
        timeout=current_app.config.get("MAIL_TIMEOUT", 15)
    ) as server:

        server.ehlo()

        if current_app.config.get("MAIL_USE_TLS"):

            server.starttls(
                context=ssl.create_default_context()
            )

            server.ehlo()

        server.login(
            mail_username,
            mail_password
        )

        server.send_message(message)

@auth.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([full_name, email, password, confirm_password]):
            flash("Please complete all required fields.", "danger")
            return redirect(url_for("auth.register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
            return redirect(url_for("auth.register"))

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("auth.register"))

        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            flash("Email address already registered.", "danger")
            return redirect(url_for("auth.register"))

        user = User(
            full_name=full_name,
            email=email,
            phone=phone,
            role="resident"
        )

        user.set_password(password)

        db.session.add(user)
        db.session.commit()

        flash("Registration successful. Please log in.", "success")

        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@auth.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):

            login_user(user)

            if user.role == "admin":
                return redirect(url_for("admin.dashboard"))

            elif user.role == "provider":
                return redirect(url_for("provider.dashboard"))

            return redirect(url_for("resident.dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("auth/login.html")


@auth.route("/dashboard")
@login_required
def dashboard():

    if current_user.role == "admin":
        return redirect(url_for("admin.dashboard"))

    elif current_user.role == "provider":
        return redirect(url_for("provider.dashboard"))

    return redirect(url_for("resident.dashboard"))


@auth.route("/logout")
@login_required
def logout():

    logout_user()

    flash("You have logged out successfully.", "success")

    return redirect(url_for("auth.login"))

# ============================================================
# FORGOT PASSWORD
# ============================================================

@auth.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip().lower()

        user = User.query.filter_by(email=email).first()

        if user:

            try:
                send_password_reset_email(user)

            except Exception:

                current_app.logger.exception(
                    "Failed to send password reset email"
                )

        # Same message whether the email exists or not.
        flash(
            "If an account exists with that email, "
            "a password reset link will be sent.",
            "info"
        )

        return redirect(url_for("auth.forgot_password"))

    return render_template("auth/forgot_password.html")

# ============================================================
# RESET PASSWORD
# ============================================================

@auth.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):

    user = verify_reset_token(token)

    if not user:
        flash(
            "This password reset link is invalid or has expired. Please request a new one.",
            "danger"
        )
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":

        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(password) < 8:
            flash(
                "Your password must contain at least 8 characters.",
                "danger"
            )
            return redirect(
                url_for("auth.reset_password", token=token)
            )

        if password != confirm_password:
            flash(
                "Your passwords do not match.",
                "danger"
            )
            return redirect(
                url_for("auth.reset_password", token=token)
            )

        try:
            user.set_password(password)
            db.session.commit()

            flash(
                "Your password has been reset successfully. Please log in.",
                "success"
            )

            return redirect(url_for("auth.login"))

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Failed to reset user password"
            )

            flash(
                "Unable to reset your password. Please try again.",
                "danger"
            )

            return redirect(
                url_for("auth.reset_password", token=token)
            )

    return render_template(
        "auth/reset_password.html",
        token=token
    )