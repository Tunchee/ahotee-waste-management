from datetime import datetime, timezone

from app.extensions import db
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import uuid

class User(UserMixin, db.Model):

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    full_name = db.Column(db.String(150), nullable=False)

    email = db.Column(
        db.String(150),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    phone = db.Column(db.String(20))

    role = db.Column(
        db.String(20),
        nullable=False,
        default="resident"
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)


    def check_password(self, password):
        return check_password_hash(
        self.password_hash,
        password
    )

class Provider(db.Model):

    __tablename__ = "providers"

    id = db.Column(db.Integer, primary_key=True)

    company_name = db.Column(
        db.String(150),
        nullable=False
    )

    contact_email = db.Column(
        db.String(150),
        unique=True
    )

    phone = db.Column(db.String(20))

    service_area = db.Column(db.String(150))

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


class Complaint(db.Model):

    __tablename__ = "complaints"

    id = db.Column(db.Integer, primary_key=True)

    reference_number = db.Column(
        db.String(30),
        unique=True,
        nullable=False,
        default=lambda: "AHO-" + uuid.uuid4().hex[:10].upper()
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    category = db.Column(
        db.String(100),
        nullable=False
    )

    description = db.Column(
        db.Text,
        nullable=False
    )

    location = db.Column(
        db.String(255),
        nullable=False
    )

    latitude = db.Column(db.Float)

    longitude = db.Column(db.Float)

    image = db.Column(db.String(255))

    status = db.Column(
        db.String(30),
        nullable=False,
        default="pending"
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    user = db.relationship(
        "User",
        backref="complaints"
    )



class ComplaintUpdate(db.Model):

    __tablename__ = "complaint_updates"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    complaint_id = db.Column(
        db.Integer,
        db.ForeignKey("complaints.id"),
        nullable=False
    )

    updated_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    status = db.Column(
        db.String(30),
        nullable=False
    )

    message = db.Column(
        db.Text,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    complaint = db.relationship(
        "Complaint",
        backref=db.backref(
            "updates",
            lazy=True,
            cascade="all, delete-orphan"
        )
    )

    updater = db.relationship("User")



class CollectionProvider(db.Model):

    __tablename__ = "collection_providers"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        unique=True
    )

    company_name = db.Column(
        db.String(150),
        nullable=False
    )

    phone = db.Column(
        db.String(30),
        nullable=False
    )

    service_area = db.Column(
        db.String(255),
        nullable=False
    )

    address = db.Column(
        db.String(255)
    )

    approved = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    user = db.relationship(
        "User",
        backref=db.backref("provider_profile", uselist=False)
    )


    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)

    description = db.Column(db.Text)

    email = db.Column(db.String(120))

    operating_hours = db.Column(db.String(150))



class CollectionTask(db.Model):

    __tablename__ = "collection_tasks"

    id = db.Column(db.Integer, primary_key=True)

    complaint_id = db.Column(
        db.Integer,
        db.ForeignKey("complaints.id"),
        nullable=False,
        unique=True
    )

    provider_id = db.Column(
        db.Integer,
        db.ForeignKey("collection_providers.id"),
        nullable=False
    )

    assigned_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    status = db.Column(
        db.String(40),
        nullable=False,
        default="assigned"
    )

    completion_notes = db.Column(db.Text)

    assigned_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    completed_at = db.Column(
        db.DateTime(timezone=True)
    )

    complaint = db.relationship(
        "Complaint",
        backref=db.backref("collection_task", uselist=False)
    )

    provider = db.relationship(
        "CollectionProvider",
        backref="tasks"
    )

    administrator = db.relationship("User")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    title = db.Column(db.String(150), nullable=False)

    message = db.Column(db.Text, nullable=False)

    link = db.Column(db.String(255))

    is_read = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    user = db.relationship(
        "User",
        backref=db.backref(
            "notifications",
            lazy=True,
            cascade="all, delete-orphan"
        )
    )

    def __repr__(self):
        return f"<Notification {self.title}>"
