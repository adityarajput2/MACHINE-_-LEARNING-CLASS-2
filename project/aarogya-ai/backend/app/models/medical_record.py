from app import db
from datetime import datetime, timezone


class MedicalRecord(db.Model):
    __tablename__ = "medical_records"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    # Lab Report | Prescription | Radiology | Discharge Summary | Insurance | Other
    description = db.Column(db.Text, nullable=True)
    file_path = db.Column(db.String(500), nullable=False)
    file_name = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(50), nullable=False)
    file_size = db.Column(db.Integer, nullable=True)  # bytes
    record_date = db.Column(db.Date, nullable=True)
    is_deleted = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Sharing
    shares = db.relationship("RecordShare", backref="record", lazy=True, cascade="all, delete-orphan")

    CATEGORIES = [
        "Lab Report", "Prescription", "Radiology", "Discharge Summary",
        "Vaccination", "Insurance", "Other"
    ]

    def to_dict(self, include_path=False):
        data = {
            "id": self.id,
            "patient_id": self.patient_id,
            "title": self.title,
            "category": self.category,
            "description": self.description,
            "file_name": self.file_name,
            "file_type": self.file_type,
            "file_size": self.file_size,
            "record_date": self.record_date.isoformat() if self.record_date else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_path:
            data["file_path"] = self.file_path
        return data


class RecordShare(db.Model):
    __tablename__ = "record_shares"

    id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("medical_records.id"), nullable=False)
    shared_with_doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    shared_by_patient_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    shared_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    is_active = db.Column(db.Boolean, default=True)
    revoked_at = db.Column(db.DateTime, nullable=True)

    doctor = db.relationship("Doctor", foreign_keys=[shared_with_doctor_id])
    patient = db.relationship("User", foreign_keys=[shared_by_patient_id])

    def to_dict(self):
        return {
            "id": self.id,
            "record_id": self.record_id,
            "shared_with_doctor_id": self.shared_with_doctor_id,
            "shared_at": self.shared_at.isoformat() if self.shared_at else None,
            "is_active": self.is_active,
        }
