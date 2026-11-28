from app import db
from datetime import datetime, timezone


class Doctor(db.Model):
    __tablename__ = "doctors"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    specialization = db.Column(db.String(150), nullable=False)
    qualification = db.Column(db.String(255), nullable=False)
    medical_reg_number = db.Column(db.String(100), unique=True, nullable=False)
    medical_reg_council = db.Column(db.String(200), nullable=True)
    experience_years = db.Column(db.Integer, default=0)
    clinic_name = db.Column(db.String(200), nullable=True)
    clinic_address = db.Column(db.Text, nullable=True)
    clinic_city = db.Column(db.String(100), nullable=True)
    clinic_state = db.Column(db.String(100), nullable=True)
    clinic_lat = db.Column(db.Float, nullable=True)
    clinic_lng = db.Column(db.Float, nullable=True)
    consultation_fee = db.Column(db.Float, default=0.0)
    bio = db.Column(db.Text, nullable=True)
    languages = db.Column(db.String(255), nullable=True)  # comma-separated
    # Document uploads
    degree_doc = db.Column(db.String(255), nullable=True)
    reg_doc = db.Column(db.String(255), nullable=True)
    id_proof = db.Column(db.String(255), nullable=True)
    # Verification
    verification_status = db.Column(
        db.String(20), default="pending"
    )  # pending | verified | rejected
    verified_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    verified_at = db.Column(db.DateTime, nullable=True)
    rejection_reason = db.Column(db.Text, nullable=True)
    is_available_online = db.Column(db.Boolean, default=True)
    rating = db.Column(db.Float, default=0.0)
    total_reviews = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    user = db.relationship("User", foreign_keys=[user_id], backref="doctor_profile")
    verifier = db.relationship("User", foreign_keys=[verified_by])
    availabilities = db.relationship("DoctorAvailability", backref="doctor", lazy=True, cascade="all, delete-orphan")
    doctor_appointments = db.relationship("Appointment", backref="doctor", lazy=True,
                                          foreign_keys="Appointment.doctor_id")

    SPECIALIZATIONS = [
        "General Physician", "Cardiologist", "Dermatologist", "Neurologist",
        "Orthopedist", "Pediatrician", "Psychiatrist", "Gynecologist",
        "Ophthalmologist", "ENT Specialist", "Gastroenterologist", "Urologist",
        "Oncologist", "Endocrinologist", "Pulmonologist", "Rheumatologist",
        "Nephrologist", "Radiologist", "Anesthesiologist", "Surgeon",
        "Dentist", "Ayurvedic Doctor", "Homeopathic Doctor", "Physiotherapist",
    ]

    def to_dict(self, public=True):
        user_data = self.user.to_dict() if self.user else {}
        data = {
            "id": self.id,
            "user_id": self.user_id,
            "full_name": user_data.get("full_name"),
            "email": user_data.get("email") if not public else None,
            "phone": user_data.get("phone") if not public else None,
            "profile_image": user_data.get("profile_image"),
            "specialization": self.specialization,
            "qualification": self.qualification,
            "medical_reg_number": self.medical_reg_number if not public else None,
            "experience_years": self.experience_years,
            "clinic_name": self.clinic_name,
            "clinic_address": self.clinic_address,
            "clinic_city": self.clinic_city,
            "clinic_state": self.clinic_state,
            "clinic_lat": self.clinic_lat,
            "clinic_lng": self.clinic_lng,
            "consultation_fee": self.consultation_fee,
            "bio": self.bio,
            "languages": self.languages,
            "verification_status": self.verification_status,
            "is_available_online": self.is_available_online,
            "rating": self.rating,
            "total_reviews": self.total_reviews,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        return data

    def __repr__(self):
        return f"<Doctor {self.user_id} [{self.specialization}] {self.verification_status}>"


class DoctorAvailability(db.Model):
    __tablename__ = "doctor_availabilities"

    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    day_of_week = db.Column(db.Integer, nullable=False)  # 0=Mon … 6=Sun
    start_time = db.Column(db.String(5), nullable=False)   # "09:00"
    end_time = db.Column(db.String(5), nullable=False)     # "17:00"
    slot_duration = db.Column(db.Integer, default=30)      # minutes
    is_active = db.Column(db.Boolean, default=True)

    def to_dict(self):
        return {
            "id": self.id,
            "doctor_id": self.doctor_id,
            "day_of_week": self.day_of_week,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "slot_duration": self.slot_duration,
            "is_active": self.is_active,
        }
