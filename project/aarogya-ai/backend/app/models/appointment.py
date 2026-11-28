from app import db
from datetime import datetime, timezone


class Appointment(db.Model):
    __tablename__ = "appointments"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    appointment_date = db.Column(db.Date, nullable=False)
    appointment_time = db.Column(db.String(5), nullable=False)   # "10:30"
    duration_minutes = db.Column(db.Integer, default=30)
    status = db.Column(db.String(20), default="pending")
    # pending | confirmed | completed | cancelled | no_show
    consultation_type = db.Column(db.String(20), default="in_person")  # in_person | online
    chief_complaint = db.Column(db.Text, nullable=True)
    notes_patient = db.Column(db.Text, nullable=True)
    notes_doctor = db.Column(db.Text, nullable=True)
    prescription_id = db.Column(db.Integer, db.ForeignKey("consultations.id"), nullable=True)
    fee_paid = db.Column(db.Boolean, default=False)
    fee_amount = db.Column(db.Float, nullable=True)
    cancel_reason = db.Column(db.Text, nullable=True)
    cancelled_by = db.Column(db.String(10), nullable=True)  # patient | doctor | admin
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    def to_dict(self, include_patient=False, include_doctor=False):
        data = {
            "id": self.id,
            "patient_id": self.patient_id,
            "doctor_id": self.doctor_id,
            "appointment_date": self.appointment_date.isoformat() if self.appointment_date else None,
            "appointment_time": self.appointment_time,
            "duration_minutes": self.duration_minutes,
            "status": self.status,
            "consultation_type": self.consultation_type,
            "chief_complaint": self.chief_complaint,
            "notes_patient": self.notes_patient,
            "fee_paid": self.fee_paid,
            "fee_amount": self.fee_amount,
            "cancel_reason": self.cancel_reason,
            "cancelled_by": self.cancelled_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_patient and self.patient:
            data["patient"] = {
                "id": self.patient.id,
                "full_name": self.patient.full_name,
                "phone": self.patient.phone,
            }
        if include_doctor and self.doctor:
            data["doctor"] = {
                "id": self.doctor.id,
                "full_name": self.doctor.user.full_name if self.doctor.user else None,
                "specialization": self.doctor.specialization,
                "clinic_name": self.doctor.clinic_name,
            }
        return data

    def __repr__(self):
        return f"<Appointment {self.id} P:{self.patient_id} D:{self.doctor_id} {self.appointment_date}>"
