
# ============================================================
# AHOTEƐ - PROVIDER ROUTES
# ============================================================

from datetime import datetime, timezone

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    abort,
    current_app
)

from flask_login import login_required, current_user

from app.extensions import db
from app.models import (
    User,
    CollectionTask,
    ComplaintUpdate,
    Notification
)


provider = Blueprint("provider", __name__)


# ============================================================
# GET APPROVED PROVIDER PROFILE
# ============================================================

def get_provider_profile():

    profile = current_user.provider_profile

    if not profile or not profile.approved:
        abort(403)

    return profile


# ============================================================
# PROVIDER DASHBOARD
# ============================================================

@provider.route("/dashboard")
@login_required
def dashboard():

    profile = get_provider_profile()

    tasks = CollectionTask.query.filter_by(
        provider_id=profile.id
    ).order_by(
        CollectionTask.assigned_at.desc()
    ).all()

    return render_template(
        "provider/dashboard.html",
        tasks=tasks
    )


# ============================================================
# START COLLECTION TASK
# ============================================================

@provider.route(
    "/tasks/<int:task_id>/start",
    methods=["POST"]
)
@login_required
def start_task(task_id):

    profile = get_provider_profile()

    # Only access tasks assigned to this provider
    task = CollectionTask.query.filter_by(
        id=task_id,
        provider_id=profile.id
    ).first_or_404()

    if task.status != "assigned":
        abort(400)

    try:

        task.status = "in_progress"
        task.complaint.status = "in_progress"

        update = ComplaintUpdate(
            complaint_id=task.complaint_id,
            updated_by=current_user.id,
            status="in_progress",
            message=(
                f"{profile.company_name} "
                "has started waste collection."
            )
        )

        db.session.add(update)
        db.session.commit()

        flash(
            "Collection task started successfully.",
            "success"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Failed to start collection task"
        )

        flash(
            "Unable to start task. Please try again.",
            "danger"
        )

        db.session.add(Notification(
        user_id=task.complaint.user_id,
        title="Waste collection started",
        message="A collection provider has started working on your waste collection complaint."
        ))

    return redirect(url_for("provider.dashboard"))


# ============================================================
# SUBMIT COLLECTION COMPLETION
# ============================================================

@provider.route(
    "/tasks/<int:task_id>/submit-completion",
    methods=["POST"]
)

@login_required
def submit_completion(task_id):

    profile = get_provider_profile()

    # Only access tasks assigned to this provider
    task = CollectionTask.query.filter_by(
        id=task_id,
        provider_id=profile.id
    ).first_or_404()

    if task.status != "in_progress":
        abort(400)

    notes = request.form.get(
        "completion_notes", ""
    ).strip()

    if not notes or len(notes) > 2000:

        flash(
            "Please provide valid completion details.",
            "danger"
        )

        return redirect(url_for("provider.dashboard"))

    try:

        task.status = "awaiting_verification"
        task.completion_notes = notes
        task.completed_at = datetime.now(timezone.utc)

        task.complaint.status = "awaiting_verification"

        update = ComplaintUpdate(
            complaint_id=task.complaint_id,
            updated_by=current_user.id,
            status="awaiting_verification",
            message=(
                "Provider submitted completion for verification: "
                f"{notes}"
            )
        )

        db.session.add(update)
        db.session.commit()

        flash(
            "Completion submitted. "
            "Awaiting administrator verification.",
            "success"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Failed to submit collection completion"
        )

        flash(
            "Unable to submit completion. Please try again.",
            "danger"
        )

        db.session.add(Notification(
        user_id=task.complaint.user_id,
        title="Collection awaiting verification",
        message="The collection provider has submitted the task for administrator verification."
        ))

    return redirect(url_for("provider.dashboard"))


# ============================================================
# PROVIDER MY PROFILE
# ============================================================

@provider.route("/profile", methods=["GET", "POST"])
@login_required
def my_profile():

    profile = get_provider_profile()

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()

        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Validate personal information
        if not full_name or not email:
            flash(
                "Full name and email are required.",
                "danger"
            )
            return redirect(url_for("provider.my_profile"))

        if len(full_name) > 150 or len(email) > 255 or len(phone) > 30:
            flash(
                "One or more profile fields are too long.",
                "danger"
            )
            return redirect(url_for("provider.my_profile"))

        # Check for duplicate email addresses
        existing_user = User.query.filter(
            User.email == email,
            User.id != current_user.id
        ).first()

        if existing_user:
            flash(
                "This email address is already registered.",
                "danger"
            )
            return redirect(url_for("provider.my_profile"))

        # Handle password changes
        if new_password:

            if not current_password:
                flash(
                    "Enter your current password to change it.",
                    "danger"
                )
                return redirect(url_for("provider.my_profile"))

            if not current_user.check_password(current_password):
                flash(
                    "Your current password is incorrect.",
                    "danger"
                )
                return redirect(url_for("provider.my_profile"))

            if len(new_password) < 8:
                flash(
                    "Your new password must contain at least 8 characters.",
                    "danger"
                )
                return redirect(url_for("provider.my_profile"))

            if new_password != confirm_password:
                flash(
                    "Your new passwords do not match.",
                    "danger"
                )
                return redirect(url_for("provider.my_profile"))

            current_user.set_password(new_password)

        # Update personal information
        current_user.full_name = full_name
        current_user.email = email
        current_user.phone = phone

        try:

            db.session.commit()

            flash(
                "Your profile has been updated successfully.",
                "success"
            )

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Failed to update provider profile"
            )

            flash(
                "Unable to update your profile. Please try again.",
                "danger"
            )

        return redirect(url_for("provider.my_profile"))

    return render_template(
        "provider/profile.html",
        provider_profile=profile
    )