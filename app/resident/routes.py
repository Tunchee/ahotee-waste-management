
import os
import uuid
from math import radians, sin, cos, sqrt, atan2

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    current_app,
    abort
)

from flask_login import login_required, current_user
from sqlalchemy import select

from app.extensions import db
from app.models import (
    User,
    Complaint,
    ComplaintUpdate,
    CollectionTask,
    CollectionProvider
)


resident = Blueprint("resident", __name__)


# =====================================================
# HELPER FUNCTIONS
# =====================================================

def calculate_distance(lat1, lon1, lat2, lon2):
    """Calculate the distance between two GPS coordinates in kilometres."""

    earth_radius = 6371

    lat1 = radians(lat1)
    lon1 = radians(lon1)
    lat2 = radians(lat2)
    lon2 = radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    )

    # Prevent floating-point rounding errors.
    a = max(0, min(1, a))

    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return earth_radius * c


def allowed_file(filename):
    """Check whether an uploaded image has an allowed extension."""

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in current_app.config["ALLOWED_EXTENSIONS"]
    )


# =====================================================
# FIND COLLECTION SERVICES
# =====================================================

@resident.route("/services")
@login_required
def find_services():

    if current_user.role != "resident":
        abort(403)

    search = request.args.get("q", "").strip()

    latitude = request.args.get("lat", type=float)
    longitude = request.args.get("lng", type=float)

    radius = request.args.get("radius", default=20, type=float)

    # Validate GPS coordinates.
    if latitude is not None and not -90 <= latitude <= 90:
        abort(400)

    if longitude is not None and not -180 <= longitude <= 180:
        abort(400)

    if (latitude is None) != (longitude is None):
        abort(400)

    if not 1 <= radius <= 100:
        radius = 20

    # Find approved collection providers.
    query = CollectionProvider.query.filter_by(
        approved=True
    )

    if search:
        query = query.filter(
            CollectionProvider.service_area.ilike(f"%{search}%")
        )

    providers = query.all()

    results = []

    # Calculate provider distances when coordinates are supplied.
    for provider in providers:

        distance = None

        if latitude is not None:

            if (
                provider.latitude is None
                or provider.longitude is None
            ):
                continue

            distance = calculate_distance(
                latitude,
                longitude,
                provider.latitude,
                provider.longitude
            )

            if distance > radius:
                continue

        results.append({
            "provider": provider,
            "distance": distance
        })

    # Sort providers by distance.
    if latitude is not None:
        results.sort(
            key=lambda item: (
                item["distance"] is None,
                item["distance"]
                if item["distance"] is not None
                else float("inf")
            )
        )

    # Prepare map points.
    map_points = [
        {
            "name": item["provider"].company_name,
            "area": item["provider"].service_area,
            "latitude": item["provider"].latitude,
            "longitude": item["provider"].longitude
        }
        for item in results
    ]

    return render_template(
        "resident/services.html",
        results=results,
        search=search,
        latitude=latitude,
        longitude=longitude,
        radius=radius,
        map_points=map_points
    )


# =====================================================
# RESIDENT DASHBOARD
# =====================================================

@resident.route("/dashboard")
@login_required
def dashboard():

    if current_user.role != "resident":
        abort(403)

    complaints = Complaint.query.filter_by(
        user_id=current_user.id
    ).order_by(
        Complaint.created_at.desc()
    ).all()

    total_complaints = len(complaints)

    pending_complaints = sum(
        1 for complaint in complaints
        if complaint.status == "pending"
    )

    resolved_complaints = sum(
        1 for complaint in complaints
        if complaint.status == "resolved"
    )

    return render_template(
        "resident/dashboard.html",
        complaints=complaints,
        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        resolved_complaints=resolved_complaints
    )


# =====================================================
# REPORT WASTE
# =====================================================

@resident.route("/report-waste", methods=["GET", "POST"])
@login_required
def report_waste():

    if current_user.role != "resident":
        abort(403)

    if request.method == "POST":

        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()

        latitude = request.form.get("latitude", "").strip()
        longitude = request.form.get("longitude", "").strip()

        image = request.files.get("image")

        allowed_categories = {
            "Uncollected household waste",
            "Overflowing dustbin",
            "Illegal dumping",
            "Commercial waste",
            "Construction waste",
            "Other"
        }

        # Validate waste category.
        if category not in allowed_categories:
            flash(
                "Please select a valid waste category.",
                "danger"
            )
            return redirect(url_for("resident.report_waste"))

        # Validate description and location.
        if not description or not location:
            flash(
                "Please provide a description and location.",
                "danger"
            )
            return redirect(url_for("resident.report_waste"))

        if len(description) > 3000 or len(location) > 255:
            flash(
                "Your description or location is too long.",
                "danger"
            )
            return redirect(url_for("resident.report_waste"))

        # Validate GPS coordinates.
        try:
            lat = float(latitude) if latitude else None
            lng = float(longitude) if longitude else None

            if lat is not None and not -90 <= lat <= 90:
                raise ValueError

            if lng is not None and not -180 <= lng <= 180:
                raise ValueError

            if (lat is None) != (lng is None):
                raise ValueError

        except ValueError:
            flash(
                "Please provide valid map coordinates.",
                "danger"
            )
            return redirect(url_for("resident.report_waste"))

        # Handle optional image upload.
        image_path = None

        if image and image.filename:

            if not allowed_file(image.filename):
                flash(
                    "Only JPG, PNG and WEBP images are accepted.",
                    "danger"
                )
                return redirect(url_for("resident.report_waste"))

            upload_folder = current_app.config["UPLOAD_FOLDER"]

            os.makedirs(upload_folder, exist_ok=True)

            extension = image.filename.rsplit(".", 1)[1].lower()

            # Generate a unique filename to avoid collisions.
            filename = f"{uuid.uuid4().hex}.{extension}"

            image_path = filename

            try:
                image.save(
                    os.path.join(upload_folder, filename)
                )

            except Exception:
                current_app.logger.exception(
                    "Failed to upload complaint image"
                )

                flash(
                    "Unable to upload the image. Please try again.",
                    "danger"
                )
                return redirect(url_for("resident.report_waste"))

        # Create complaint.
        complaint = Complaint(
            user_id=current_user.id,
            category=category,
            description=description,
            location=location,
            latitude=lat,
            longitude=lng,
            image=image_path
        )

        try:
            db.session.add(complaint)

            # Generate complaint ID before creating its update.
            db.session.flush()

            # Create initial complaint tracking update.
            initial_update = ComplaintUpdate(
                complaint_id=complaint.id,
                updated_by=current_user.id,
                status="pending",
                message="Waste complaint successfully submitted."
            )

            db.session.add(initial_update)

            db.session.commit()

        except Exception:

            db.session.rollback()

            # Delete uploaded image if database transaction fails.
            if image_path:

                file_path = os.path.join(
                    current_app.config["UPLOAD_FOLDER"],
                    image_path
                )

                if os.path.exists(file_path):
                    os.remove(file_path)

            current_app.logger.exception(
                "Failed to save waste complaint"
            )

            flash(
                "Unable to submit your complaint. Please try again.",
                "danger"
            )

            return redirect(url_for("resident.report_waste"))

        flash(
            f"Complaint submitted successfully! Reference: "
            f"{complaint.reference_number}",
            "success"
        )

        return redirect(url_for("resident.dashboard"))

    return render_template("resident/report_waste.html")


# =====================================================
# VIEW MY COMPLAINTS
# =====================================================

@resident.route("/complaints")
@login_required
def my_complaints():

    if current_user.role != "resident":
        abort(403)

    complaints = Complaint.query.filter_by(
        user_id=current_user.id
    ).order_by(
        Complaint.created_at.desc()
    ).all()

    return render_template(
        "resident/my_complaints.html",
        complaints=complaints
    )


# =====================================================
# TRACK INDIVIDUAL COMPLAINT
# =====================================================

@resident.route("/complaints/<int:complaint_id>")
@login_required
def track_complaint(complaint_id):

    if current_user.role != "resident":
        abort(403)

    complaint = db.session.execute(
        select(Complaint).where(
            Complaint.id == complaint_id,
            Complaint.user_id == current_user.id
        )
    ).scalar_one_or_none()

    if complaint is None:
        abort(404)

    task = CollectionTask.query.filter_by(
        complaint_id=complaint.id
    ).first()

    return render_template(
        "resident/track_complaint.html",
        complaint=complaint,
        task=task
    )



# =====================================================
# RESIDENT MY PROFILE
# =====================================================

@resident.route("/profile", methods=["GET", "POST"])
@login_required
def my_profile():

    if current_user.role != "resident":
        abort(403)

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()

        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Validate personal information.
        if not full_name or not email:
            flash(
                "Full name and email are required.",
                "danger"
            )
            return redirect(url_for("resident.my_profile"))

        if len(full_name) > 150 or len(email) > 255 or len(phone) > 30:
            flash(
                "One or more profile fields are too long.",
                "danger"
            )
            return redirect(url_for("resident.my_profile"))

        # Check whether another account uses this email.
        existing_user = User.query.filter(
            User.email == email,
            User.id != current_user.id
        ).first()

        if existing_user:
            flash(
                "This email address is already registered.",
                "danger"
            )
            return redirect(url_for("resident.my_profile"))

        # Change password only when a new password is provided.
        if new_password:

            if not current_password:
                flash(
                    "Enter your current password to change it.",
                    "danger"
                )
                return redirect(url_for("resident.my_profile"))

            if not current_user.check_password(current_password):
                flash(
                    "Your current password is incorrect.",
                    "danger"
                )
                return redirect(url_for("resident.my_profile"))

            if len(new_password) < 8:
                flash(
                    "Your new password must contain at least 8 characters.",
                    "danger"
                )
                return redirect(url_for("resident.my_profile"))

            if new_password != confirm_password:
                flash(
                    "Your new passwords do not match.",
                    "danger"
                )
                return redirect(url_for("resident.my_profile"))

            current_user.set_password(new_password)

        # Update account information.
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
                "Failed to update resident profile"
            )

            flash(
                "Unable to update your profile. Please try again.",
                "danger"
            )

        return redirect(url_for("resident.my_profile"))

    return render_template(
        "resident/profile.html"
    )
