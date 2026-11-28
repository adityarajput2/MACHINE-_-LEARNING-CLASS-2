from flask import Blueprint, request, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models.user import User
from app.models.appointment import Appointment
from app.models.consultation import Consultation
from app.models.medical_record import MedicalRecord
from app.models.notification import Notification
from app.utils.helpers import roles_required, get_current_user, success, error, log_action
import os

patient_bp = Blueprint("patient", __name__)


@patient_bp.route("/dashboard", methods=["GET"])
@jwt_required()
def dashboard():
    user = get_current_user()
    if not user or user.role != "patient":
        return error("Access denied", 403)

    upcoming = Appointment.query.filter_by(patient_id=user.id, status="confirmed").count()
    pending = Appointment.query.filter_by(patient_id=user.id, status="pending").count()
    total_records = MedicalRecord.query.filter_by(patient_id=user.id, is_deleted=False).count()
    total_consultations = Consultation.query.filter_by(patient_id=user.id).count()
    unread_notifications = Notification.query.filter_by(user_id=user.id, is_read=False).count()

    # Recent appointments
    recent_appointments = (
        Appointment.query.filter_by(patient_id=user.id)
        .order_by(Appointment.created_at.desc())
        .limit(5)
        .all()
    )

    return success({
        "user": user.to_dict(),
        "stats": {
            "upcoming_appointments": upcoming,
            "pending_appointments": pending,
            "total_records": total_records,
            "total_consultations": total_consultations,
            "unread_notifications": unread_notifications,
        },
        "recent_appointments": [a.to_dict(include_doctor=True) for a in recent_appointments],
    })


@patient_bp.route("/notifications", methods=["GET"])
@jwt_required()
def get_notifications():
    user = get_current_user()
    if not user:
        return error("Not found", 404)
    notifs = (Notification.query.filter_by(user_id=user.id)
              .order_by(Notification.created_at.desc())
              .limit(50).all())
    return success([n.to_dict() for n in notifs])


@patient_bp.route("/notifications/<int:notif_id>/read", methods=["PUT"])
@jwt_required()
def mark_read(notif_id):
    user = get_current_user()
    notif = Notification.query.filter_by(id=notif_id, user_id=user.id).first()
    if not notif:
        return error("Notification not found", 404)
    notif.is_read = True
    db.session.commit()
    return success(message="Marked as read")


@patient_bp.route("/notifications/mark-all-read", methods=["PUT"])
@jwt_required()
def mark_all_read():
    user = get_current_user()
    Notification.query.filter_by(user_id=user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return success(message="All notifications marked as read")


@patient_bp.route("/health-summary", methods=["GET"])
@jwt_required()
def health_summary():
    user = get_current_user()
    if not user or user.role != "patient":
        return error("Access denied", 403)
    consultations = (Consultation.query.filter_by(patient_id=user.id)
                     .order_by(Consultation.created_at.desc()).limit(3).all())
    return success({
        "blood_group": user.blood_group,
        "age": _calculate_age(user.date_of_birth),
        "gender": user.gender,
        "recent_consultations": [c.to_dict() for c in consultations],
    })


def _calculate_age(dob):
    if not dob:
        return None
    from datetime import date
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
