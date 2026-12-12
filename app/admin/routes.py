
# ============================================================
# AHOTEƐ - ADMIN ROUTES
# ============================================================

from io import BytesIO
from datetime import datetime, timezone

from flask import send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)

from datetime import datetime, timezone
from sqlalchemy import func, case

from flask import (
    current_app,
    Blueprint,
    render_template,
    abort,
    request,
    redirect,
    url_for,
    flash
)

from flask_login import login_required, current_user

from app.extensions import db

from app.models import (
    User,
    CollectionProvider,
    CollectionTask,
    Complaint,
    ComplaintUpdate,
    Notification
)

from app.data.ghana_districts import DISTRICTS_BY_REGION


admin = Blueprint("admin", __name__)


# ============================================================
# ADMIN DASHBOARD
# ============================================================

@admin.route("/dashboard")
@login_required
def dashboard():

    if current_user.role != "admin":
        abort(403)

    # Resident statistics
    total_residents = User.query.filter_by(
        role="resident"
    ).count()

    # Complaint statistics
    total_complaints = Complaint.query.count()

    pending_complaints = Complaint.query.filter_by(
        status="pending"
    ).count()

    resolved_complaints = Complaint.query.filter_by(
        status="resolved"
    ).count()

    # Provider statistics
    total_providers = CollectionProvider.query.count()

    approved_providers = CollectionProvider.query.filter_by(
        approved=True
    ).count()

    # Collection verification statistics
    awaiting_verification = CollectionTask.query.filter_by(
        status="awaiting_verification"
    ).count()

    return render_template(
        "admin/dashboard.html",
        total_residents=total_residents,
        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        resolved_complaints=resolved_complaints,
        total_providers=total_providers,
        approved_providers=approved_providers,
        awaiting_verification=awaiting_verification
    )


# ============================================================
# UPDATE COMPLAINT
# ============================================================

@admin.route(
    "/complaints/<int:complaint_id>/update",
    methods=["POST"]
)
@login_required
def update_complaint(complaint_id):

    if current_user.role != "admin":
        abort(403)

    complaint = db.session.get(
        Complaint,
        complaint_id
    )

    if complaint is None:
        abort(404)

    allowed_statuses = {
        "pending",
        "assigned",
        "in_progress",
        "awaiting_verification",
        "resolved"
    }

    new_status = request.form.get(
        "status", ""
    ).strip()

    message = request.form.get(
        "message", ""
    ).strip()

    if new_status not in allowed_statuses:
        abort(400)

    if not message or len(message) > 1000:

        flash(
            "Please enter a valid update message.",
            "danger"
        )

        return redirect(url_for("admin.dashboard"))

    try:

        complaint.status = new_status

        update = ComplaintUpdate(
            complaint_id=complaint.id,
            updated_by=current_user.id,
            status=new_status,
            message=message
        )

        db.session.add(update)
        db.session.commit()

        flash(
            "Complaint updated successfully.",
            "success"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Failed to update complaint"
        )

        flash(
            "Unable to update complaint.",
            "danger"
        )

        db.session.add(Notification(
        user_id=complaint.user_id,
        title="Complaint status updated",
        message=f"Your complaint status has been updated to: {status.replace('_', ' ').title()}."
        ))

    return redirect(url_for("admin.dashboard"))




# ============================================================
# ASSIGN PROVIDER TO COMPLAINT
# ============================================================

@admin.route(
    "/complaints/<int:complaint_id>/assign",
    methods=["POST"]
)
@login_required
def assign_provider(complaint_id):

    if current_user.role != "admin":
        abort(403)

    complaint = db.session.get(
        Complaint,
        complaint_id
    )

    if complaint is None:
        abort(404)

    provider_id = request.form.get(
        "provider_id",
        type=int
    )

    provider = (
        db.session.get(CollectionProvider, provider_id)
        if provider_id else None
    )

    if not provider or not provider.approved:

        flash(
            "Select an approved collection provider.",
            "danger"
        )

        return redirect(url_for("admin.complaints"))

    if complaint.status != "pending":

        flash(
            "Only pending complaints can be assigned.",
            "danger"
        )

        return redirect(url_for("admin.complaints"))

    try:

        task = CollectionTask(
            complaint_id=complaint.id,
            provider_id=provider.id,
            assigned_by=current_user.id,
            status="assigned"
        )

        complaint.status = "assigned"

        update = ComplaintUpdate(
            complaint_id=complaint.id,
            updated_by=current_user.id,
            status="assigned",
            message=f"Assigned to {provider.company_name}."
        )

        db.session.add(task)
        db.session.add(update)
        db.session.commit()

        flash(
            "Complaint successfully assigned.",
            "success"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Failed to assign collection provider"
        )

        flash(
            "Unable to assign provider. Please try again.",
            "danger"
        )

        db.session.add(Notification(
        user_id=complaint.user_id,
        title="Collection provider assigned",
        message=f"{provider.company_name} has been assigned to handle your waste collection complaint."
        ))

    return redirect(url_for("admin.complaints"))


# ============================================================
# VIEW COMPLAINTS
# ============================================================

@admin.route("/complaints")
@login_required
def complaints():

    if current_user.role != "admin":
        abort(403)

    all_complaints = Complaint.query.order_by(
        Complaint.created_at.desc()
    ).all()

    providers = CollectionProvider.query.filter_by(
        approved=True
    ).all()

    return render_template(
        "admin/complaints.html",
        complaints=all_complaints,
        providers=providers
    )


# ============================================================
# PROVIDER MANAGEMENT
# ============================================================

@admin.route("/providers", methods=["GET", "POST"])
@login_required
def manage_providers():

    if current_user.role != "admin":
        abort(403)

    if request.method == "POST":

        # GET FORM DATA
        user_id = request.form.get(
            "user_id",
            type=int
        )

        company_name = request.form.get(
            "company_name", ""
        ).strip()

        phone = request.form.get(
            "phone", ""
        ).strip()

        region = request.form.get(
            "region", ""
        ).strip()

        district = request.form.get(
            "district", ""
        ).strip()

        address = request.form.get(
            "address", ""
        ).strip()

        email = request.form.get(
            "email", ""
        ).strip()

        description = request.form.get(
            "description", ""
        ).strip()

        latitude = request.form.get(
            "latitude", ""
        ).strip()

        longitude = request.form.get(
            "longitude", ""
        ).strip()

        # VALIDATE REQUIRED DETAILS
        if not company_name or not phone:

            flash(
                "Company name and phone number are required.",
                "danger"
            )

            return redirect(
                url_for("admin.manage_providers")
            )

        # VALIDATE REGION AND DISTRICT
        if (
            region not in DISTRICTS_BY_REGION
            or district not in DISTRICTS_BY_REGION.get(region, [])
        ):

            flash(
                "Please select a valid Ghana region and district.",
                "danger"
            )

            return redirect(
                url_for("admin.manage_providers")
            )

        service_area = f"{region} - {district}"

        # FIXED OPERATING HOURS
        operating_hours = "6:00 AM - 3:00 PM"

        # VALIDATE COORDINATES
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
                "Please enter valid provider coordinates. "
                "Both latitude and longitude are required together.",
                "danger"
            )

            return redirect(
                url_for("admin.manage_providers")
            )

        # VALIDATE PROVIDER ACCOUNT
        user = (
            db.session.get(User, user_id)
            if user_id else None
        )

        if (
            not user
            or user.role != "provider"
            or user.provider_profile
        ):

            flash(
                "Select an eligible provider account.",
                "danger"
            )

            return redirect(
                url_for("admin.manage_providers")
            )

        # CREATE PROVIDER PROFILE
        try:

            provider = CollectionProvider(
                user_id=user.id,
                company_name=company_name,
                phone=phone,
                service_area=service_area,
                address=address or None,
                email=email or None,
                description=description or None,
                operating_hours=operating_hours,
                latitude=lat,
                longitude=lng,
                approved=False
            )

            db.session.add(provider)
            db.session.commit()

            flash(
                "Provider profile created successfully. "
                "Approval is still required.",
                "success"
            )

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Failed to create collection provider"
            )

            flash(
                "Unable to create provider profile.",
                "danger"
            )

        return redirect(
            url_for("admin.manage_providers")
        )

    # GET REGISTERED PROVIDERS
    providers = CollectionProvider.query.order_by(
        CollectionProvider.created_at.desc()
    ).all()

    # GET ELIGIBLE PROVIDER ACCOUNTS
    eligible_users = User.query.filter(
        User.role == "provider",
        ~User.provider_profile.has()
    ).order_by(
        User.full_name.asc()
    ).all()

    # LOAD GHANA REGION DATA
    regions = sorted(DISTRICTS_BY_REGION.keys())

    return render_template(
        "admin/providers.html",
        providers=providers,
        eligible_users=eligible_users,
        regions=regions,
        districts_by_region=DISTRICTS_BY_REGION
    )


# ============================================================
# APPROVE PROVIDER
# ============================================================

@admin.route(
    "/providers/<int:provider_id>/approve",
    methods=["POST"]
)
@login_required
def approve_provider(provider_id):

    if current_user.role != "admin":
        abort(403)

    provider = db.session.get(
        CollectionProvider,
        provider_id
    )

    if provider is None:
        abort(404)

    try:

        provider.approved = True
        db.session.commit()

        flash(
            "Collection provider approved.",
            "success"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Failed to approve collection provider"
        )

        flash(
            "Unable to approve provider.",
            "danger"
        )

    return redirect(
        url_for("admin.manage_providers")
    )


# ============================================================
# VERIFY COLLECTION SUBMISSION
# ============================================================

@admin.route(
    "/tasks/<int:task_id>/verify",
    methods=["POST"]
)
@login_required
def verify_collection(task_id):

    if current_user.role != "admin":
        abort(403)

    task = db.session.get(
        CollectionTask,
        task_id
    )

    if task is None:
        abort(404)

    if task.status != "awaiting_verification":
        abort(400)

    decision = request.form.get(
        "decision", ""
    ).strip()

    message = request.form.get(
        "message", ""
    ).strip()

    if decision not in {"approve", "reject"}:
        abort(400)

    if not message or len(message) > 1000:

        flash(
            "Please provide valid verification remarks.",
            "danger"
        )

        return redirect(
            url_for("admin.verify_collections")
        )

    try:

        if decision == "approve":

            # APPROVE COLLECTION
            task.status = "resolved"
            task.complaint.status = "resolved"

            update_status = "resolved"

            update_message = (
                f"Collection approved by administrator. {message}"
            )

        else:

            # REJECT COLLECTION
            task.status = "in_progress"
            task.complaint.status = "in_progress"

            # CLEAR PREVIOUS SUBMISSION DETAILS
            task.completion_notes = None
            task.completed_at = None

            update_status = "in_progress"

            update_message = (
                "Collection rejected. Provider must correct the work "
                f"and resubmit. Administrator remarks: {message}"
            )

        # RECORD ADMINISTRATOR DECISION
        update = ComplaintUpdate(
            complaint_id=task.complaint_id,
            updated_by=current_user.id,
            status=update_status,
            message=update_message
        )

        if decision == "approve":
            notification_title = "Complaint resolved"
            notification_message = (
                "Your waste collection has been verified and your complaint "
                "has been successfully resolved."
        )
        else:

            notification_title = "Collection requires attention"
            notification_message = (
                "Your collection submission was not approved. "
                "The provider has been asked to address the issue."
            )

        db.session.add(Notification(
        user_id=task.complaint.user_id,
        title=notification_title,
        message=notification_message
        ))

        db.session.add(update)
        db.session.commit()

        if decision == "approve":

            flash(
                "Collection approved successfully.",
                "success"
            )

        else:

            flash(
                "Collection rejected. Provider can correct the "
                "work and submit it again.",
                "warning"
            )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Failed to verify collection"
        )

        flash(
            "Unable to process verification.",
            "danger"
        )

    return redirect(
        url_for("admin.verify_collections")
    )


# ============================================================
# VIEW COLLECTIONS AWAITING VERIFICATION
# ============================================================

@admin.route("/verify-collections")
@login_required
def verify_collections():

    if current_user.role != "admin":
        abort(403)

    tasks = CollectionTask.query.filter_by(
        status="awaiting_verification"
    ).order_by(
        CollectionTask.assigned_at.desc()
    ).all()

    return render_template(
        "admin/verify_collections.html",
        tasks=tasks
    )



# ============================================================
# ADMIN REPORTS AND ANALYTICS
# ============================================================

@admin.route("/reports")
@login_required
def reports():

    if current_user.role != "admin":
        abort(403)

    # --------------------------------------------------------
    # 1. COMPLAINT STATISTICS
    # --------------------------------------------------------

    total_complaints = Complaint.query.count()

    pending_complaints = Complaint.query.filter_by(
        status="pending"
    ).count()

    resolved_complaints = Complaint.query.filter_by(
        status="resolved"
    ).count()

    in_progress_complaints = Complaint.query.filter_by(
        status="in_progress"
    ).count()

    awaiting_verification = CollectionTask.query.filter_by(
        status="awaiting_verification"
    ).count()

    # --------------------------------------------------------
    # 2. PROVIDER STATISTICS
    # --------------------------------------------------------

    total_providers = CollectionProvider.query.count()

    approved_providers = CollectionProvider.query.filter_by(
        approved=True
    ).count()

    # --------------------------------------------------------
    # 3. MONTHLY COMPLAINT TRENDS - LAST 6 MONTHS
    # --------------------------------------------------------

    now = datetime.now(timezone.utc)

    current_month = now.replace(
        day=1,
        hour=0,
        minute=0,
        second=0,
        microsecond=0
    )

    months = []

    for offset in range(5, -1, -1):

        month_number = current_month.month - offset
        year = current_month.year

        while month_number <= 0:
            month_number += 12
            year -= 1

        months.append((year, month_number))

    six_months_ago = datetime(
        months[0][0],
        months[0][1],
        1,
        tzinfo=timezone.utc
    )

    monthly_records = Complaint.query.filter(
        Complaint.created_at >= six_months_ago
    ).all()

    monthly_counts = {
        month: 0 for month in months
    }

    for complaint in monthly_records:

        if complaint.created_at:

            key = (
                complaint.created_at.year,
                complaint.created_at.month
            )

            if key in monthly_counts:
                monthly_counts[key] += 1

    monthly_labels = [
        datetime(year, month, 1).strftime("%b %Y")
        for year, month in months
    ]

    monthly_values = [
        monthly_counts[month]
        for month in months
    ]

    # --------------------------------------------------------
    # 4. PROVIDER PERFORMANCE
    # --------------------------------------------------------

    provider_records = db.session.query(
        CollectionProvider.id,
        CollectionProvider.company_name,
        func.count(CollectionTask.id).label("total_tasks"),
        func.sum(
            case(
                (CollectionTask.status == "resolved", 1),
                else_=0
            )
        ).label("resolved_tasks")
    ).outerjoin(
        CollectionTask,
        CollectionTask.provider_id == CollectionProvider.id
    ).group_by(
        CollectionProvider.id,
        CollectionProvider.company_name
    ).order_by(
        func.count(CollectionTask.id).desc()
    ).all()

    provider_performance = []

    for record in provider_records:

        total_tasks = record.total_tasks or 0
        resolved_tasks = record.resolved_tasks or 0

        completion_rate = (
            (resolved_tasks / total_tasks) * 100
            if total_tasks else 0
        )

        provider_performance.append({
            "company_name": record.company_name,
            "total_tasks": total_tasks,
            "resolved_tasks": resolved_tasks,
            "completion_rate": round(completion_rate, 1)
        })

    # --------------------------------------------------------
    # 5. AVERAGE COLLECTION DURATION
    # --------------------------------------------------------

    completed_tasks = CollectionTask.query.filter(
        CollectionTask.status == "resolved",
        CollectionTask.assigned_at.isnot(None),
        CollectionTask.completed_at.isnot(None)
    ).all()

    durations = []

    for task in completed_tasks:

        duration = (
            task.completed_at - task.assigned_at
        ).total_seconds() / 3600

        if duration >= 0:
            durations.append(duration)

    average_completion_hours = (
        round(sum(durations) / len(durations), 1)
        if durations else 0
    )

    # --------------------------------------------------------
    # 6. RENDER REPORTS PAGE
    # --------------------------------------------------------

    return render_template(
        "admin/reports.html",

        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        resolved_complaints=resolved_complaints,
        in_progress_complaints=in_progress_complaints,
        awaiting_verification=awaiting_verification,

        total_providers=total_providers,
        approved_providers=approved_providers,

        monthly_labels=monthly_labels,
        monthly_values=monthly_values,

        provider_performance=provider_performance,

        average_completion_hours=average_completion_hours
    )


def _build_export_report_data():
    """Collect current statistics for PDF and Excel exports."""

    total_complaints = Complaint.query.count()
    pending_complaints = Complaint.query.filter_by(status="pending").count()
    resolved_complaints = Complaint.query.filter_by(status="resolved").count()
    in_progress_complaints = Complaint.query.filter_by(
        status="in_progress"
    ).count()

    awaiting_verification = CollectionTask.query.filter_by(
        status="awaiting_verification"
    ).count()

    total_providers = CollectionProvider.query.count()
    approved_providers = CollectionProvider.query.filter_by(
        approved=True
    ).count()

    # Build the last six calendar months.
    now = datetime.now(timezone.utc)
    current_month = now.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )

    months = []

    for offset in range(5, -1, -1):
        month_number = current_month.month - offset
        year = current_month.year

        while month_number <= 0:
            month_number += 12
            year -= 1

        months.append((year, month_number))

    six_months_ago = datetime(
        months[0][0], months[0][1], 1, tzinfo=timezone.utc
    )

    monthly_records = Complaint.query.filter(
        Complaint.created_at >= six_months_ago
    ).all()

    monthly_counts = {month: 0 for month in months}

    for complaint in monthly_records:
        if complaint.created_at:
            key = (
                complaint.created_at.year,
                complaint.created_at.month
            )

            if key in monthly_counts:
                monthly_counts[key] += 1

    monthly_data = []

    for year, month in months:
        label = datetime(year, month, 1).strftime("%b %Y")
        monthly_data.append({
            "month": label,
            "complaints": monthly_counts[(year, month)]
        })

    # Provider performance.
    provider_records = db.session.query(
        CollectionProvider.id,
        CollectionProvider.company_name,
        func.count(CollectionTask.id).label("total_tasks"),
        func.sum(
            case(
                (CollectionTask.status == "resolved", 1),
                else_=0
            )
        ).label("resolved_tasks")
    ).outerjoin(
        CollectionTask,
        CollectionTask.provider_id == CollectionProvider.id
    ).group_by(
        CollectionProvider.id,
        CollectionProvider.company_name
    ).order_by(
        func.count(CollectionTask.id).desc()
    ).all()

    provider_data = []

    for record in provider_records:
        total_tasks = record.total_tasks or 0
        resolved_tasks = record.resolved_tasks or 0

        completion_rate = (
            (resolved_tasks / total_tasks) * 100
            if total_tasks else 0
        )

        provider_data.append({
            "company_name": record.company_name,
            "total_tasks": total_tasks,
            "resolved_tasks": resolved_tasks,
            "completion_rate": round(completion_rate, 1)
        })

    # Average assignment-to-provider-submission duration.
    completed_tasks = CollectionTask.query.filter(
        CollectionTask.status == "resolved",
        CollectionTask.assigned_at.isnot(None),
        CollectionTask.completed_at.isnot(None)
    ).all()

    durations = []

    for task in completed_tasks:
        start = task.assigned_at
        end = task.completed_at

        # Handle timestamps returned without timezone information.
        if start.tzinfo is None and end.tzinfo is not None:
            start = start.replace(tzinfo=end.tzinfo)
        elif end.tzinfo is None and start.tzinfo is not None:
            end = end.replace(tzinfo=start.tzinfo)

        duration = (end - start).total_seconds() / 3600

        if duration >= 0:
            durations.append(duration)

    average_hours = (
        round(sum(durations) / len(durations), 1)
        if durations else 0
    )

    return {
        "total_complaints": total_complaints,
        "pending_complaints": pending_complaints,
        "resolved_complaints": resolved_complaints,
        "in_progress_complaints": in_progress_complaints,
        "awaiting_verification": awaiting_verification,
        "total_providers": total_providers,
        "approved_providers": approved_providers,
        "average_hours": average_hours,
        "monthly_data": monthly_data,
        "provider_data": provider_data
    }


@admin.route("/reports/export/excel")
@login_required
def export_reports_excel():

    if current_user.role != "admin":
        abort(403)

    data = _build_export_report_data()

    workbook = Workbook()

    # Summary worksheet.
    summary = workbook.active
    summary.title = "Summary"

    summary.append(["AHOTEE - WASTE MANAGEMENT REPORT"])
    summary.append(["Generated", datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M UTC"
    )])
    summary.append([])
    summary.append(["Metric", "Value"])

    summary_rows = [
        ["Total Complaints", data["total_complaints"]],
        ["Pending Complaints", data["pending_complaints"]],
        ["In Progress Complaints", data["in_progress_complaints"]],
        ["Resolved Complaints", data["resolved_complaints"]],
        ["Awaiting Verification", data["awaiting_verification"]],
        ["Total Providers", data["total_providers"]],
        ["Approved Providers", data["approved_providers"]],
        ["Average Collection Time (Hours)", data["average_hours"]]
    ]

    for row in summary_rows:
        summary.append(row)

    # Monthly trends worksheet.
    monthly = workbook.create_sheet("Monthly Trends")
    monthly.append(["Month", "Complaints"])

    for item in data["monthly_data"]:
        monthly.append([item["month"], item["complaints"]])

    # Provider performance worksheet.
    providers = workbook.create_sheet("Provider Performance")

    providers.append([
        "Provider",
        "Assigned Tasks",
        "Resolved Tasks",
        "Completion Rate (%)"
    ])

    for item in data["provider_data"]:
        providers.append([
            item["company_name"],
            item["total_tasks"],
            item["resolved_tasks"],
            item["completion_rate"]
        ])

    # Style worksheet headings and adjust column widths.
    for worksheet in workbook.worksheets:
        worksheet.freeze_panes = "A2"

        for cell in worksheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(
                start_color="173B35",
                end_color="173B35",
                fill_type="solid"
            )
            cell.alignment = Alignment(horizontal="center")

        for column_cells in worksheet.columns:
            max_length = max(
                len(str(cell.value or ""))
                for cell in column_cells
            )
            column_letter = column_cells[0].column_letter
            worksheet.column_dimensions[column_letter].width = min(
                max_length + 4, 40
            )

    # Make the summary title stand out.
    summary["A1"].font = Font(
        bold=True,
        size=16,
        color="173B35"
    )

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    filename = (
        f"ahotee_report_{datetime.now(timezone.utc).strftime('%Y%m%d')}.xlsx"
    )

    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )


@admin.route("/reports/export/pdf")
@login_required
def export_reports_pdf():

    if current_user.role != "admin":
        abort(403)

    data = _build_export_report_data()

    output = BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=35,
        leftMargin=35,
        topMargin=35,
        bottomMargin=35
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(
        Paragraph("AHOTEE - WASTE MANAGEMENT REPORT", styles["Title"])
    )

    generated = datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M UTC"
    )

    elements.append(
        Paragraph(f"Generated: {generated}", styles["Normal"])
    )

    elements.append(Spacer(1, 20))

    # Summary table.
    elements.append(
        Paragraph("System Overview", styles["Heading2"])
    )

    summary_rows = [
        ["Metric", "Value"],
        ["Total Complaints", data["total_complaints"]],
        ["Pending Complaints", data["pending_complaints"]],
        ["In Progress Complaints", data["in_progress_complaints"]],
        ["Resolved Complaints", data["resolved_complaints"]],
        ["Awaiting Verification", data["awaiting_verification"]],
        ["Total Providers", data["total_providers"]],
        ["Approved Providers", data["approved_providers"]],
        ["Average Collection Time (Hours)", data["average_hours"]]
    ]

    summary_table = Table(summary_rows, colWidths=[300, 120])

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173B35")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    elements.append(summary_table)
    elements.append(Spacer(1, 25))

    # Monthly trends table.
    elements.append(
        Paragraph("Monthly Complaint Trends", styles["Heading2"])
    )

    monthly_rows = [["Month", "Complaints"]]

    for item in data["monthly_data"]:
        monthly_rows.append([
            item["month"],
            item["complaints"]
        ])

    monthly_table = Table(monthly_rows, colWidths=[200, 150])

    monthly_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173B35")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 8)
    ]))

    elements.append(monthly_table)
    elements.append(Spacer(1, 25))

    # Provider performance table.
    elements.append(
        Paragraph("Provider Performance", styles["Heading2"])
    )

    provider_rows = [[
        "Provider",
        "Assigned Tasks",
        "Resolved Tasks",
        "Completion Rate (%)"
    ]]

    for item in data["provider_data"]:
        provider_rows.append([
            item["company_name"],
            item["total_tasks"],
            item["resolved_tasks"],
            item["completion_rate"]
        ])

    if len(provider_rows) == 1:
        provider_rows.append(["No providers found", 0, 0, 0])

    provider_table = Table(
        provider_rows,
        colWidths=[300, 120, 120, 150],
        repeatRows=1
    )

    provider_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173B35")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    elements.append(provider_table)

    document.build(elements)
    output.seek(0)

    filename = (
        f"ahotee_report_{datetime.now(timezone.utc).strftime('%Y%m%d')}.pdf"
    )

    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype="application/pdf"
    )