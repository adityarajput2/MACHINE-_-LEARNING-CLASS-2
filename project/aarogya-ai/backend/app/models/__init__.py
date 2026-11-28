# app/models/__init__.py
# Import all models so SQLAlchemy discovers them
from app.models.user import User
from app.models.doctor import Doctor, DoctorAvailability
from app.models.appointment import Appointment
from app.models.medical_record import MedicalRecord, RecordShare
from app.models.consultation import Consultation, ConsultationMessage
from app.models.audit_log import AuditLog
from app.models.notification import Notification
