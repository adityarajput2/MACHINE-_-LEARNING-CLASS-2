from flask import Blueprint, request, current_app, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models.doctor import Doctor, DoctorAvailability
from app.models.user import User
from app.models.appointment import Appointment
from app.models.notification import Notification
from app.utils.helpers import roles_required, get_current_user, success, error, log_action, save_file
import os
import math
from datetime import date, datetime, timezone

doctor_bp = Blueprint("doctor", __name__)


# ─── Doctor profile (self) ───────────────────────────────────────────────────

@doctor_bp.route("/profile", methods=["GET"])
@jwt_required()
def get_own_profile():
    user = get_current_user()
    if not user or user.role != "doctor":
        return error("Access denied", 403)
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    if not doctor:
        return error("Doctor profile not found", 404)
    return success(doctor.to_dict(public=False))


@doctor_bp.route("/profile", methods=["PUT"])
@jwt_required()
def update_profile():
    user = get_current_user()
    if not user or user.role != "doctor":
        return error("Access denied", 403)
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    if not doctor:
        return error("Doctor profile not found", 404)
    data = request.get_json(silent=True) or {}
    allowed = ["specialization", "qualification", "experience_years", "clinic_name",
               "clinic_address", "clinic_city", "clinic_state", "clinic_lat", "clinic_lng",
               "consultation_fee", "bio", "languages", "is_available_online"]
    for field in allowed:
        if field in data:
            setattr(doctor, field, data[field])
    # Also update user fields
    user_fields = ["full_name", "phone"]
    for f in user_fields:
        if f in data:
            setattr(user, f, data[f])
    db.session.commit()
    log_action("DOCTOR_PROFILE_UPDATE", "doctor", doctor.id, None, user.id)
    return success(doctor.to_dict(public=False), "Profile updated")


# ─── Upload verification documents ──────────────────────────────────────────

@doctor_bp.route("/upload-documents", methods=["POST"])
@jwt_required()
def upload_documents():
    user = get_current_user()
    if not user or user.role != "doctor":
        return error("Access denied", 403)
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    if not doctor:
        return error("Doctor profile not found", 404)

    allowed_ext = current_app.config["ALLOWED_DOC_EXTENSIONS"]
    updated = []
    for doc_type in ("degree_doc", "reg_doc", "id_proof"):
        if doc_type in request.files:
            try:
                fname, _ = save_file(request.files[doc_type], "doctor_docs", allowed_ext)
                setattr(doctor, doc_type, fname)
                updated.append(doc_type)
            except ValueError as e:
                return error(str(e))

    if updated:
        db.session.commit()
        log_action("DOCTOR_DOCS_UPLOAD", "doctor", doctor.id, f"Docs: {updated}", user.id)
        return success(message=f"Documents uploaded: {', '.join(updated)}")
    return error("No documents provided")


# ─── Availability management ─────────────────────────────────────────────────

@doctor_bp.route("/availability", methods=["GET"])
@jwt_required()
def get_availability():
    user = get_current_user()
    if not user or user.role != "doctor":
        return error("Access denied", 403)
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    if not doctor:
        return error("Doctor profile not found", 404)
    slots = DoctorAvailability.query.filter_by(doctor_id=doctor.id).all()
    return success([s.to_dict() for s in slots])


@doctor_bp.route("/availability", methods=["POST"])
@jwt_required()
def set_availability():
    user = get_current_user()
    if not user or user.role != "doctor":
        return error("Access denied", 403)
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    if not doctor:
        return error("Doctor profile not found", 404)
    data = request.get_json(silent=True) or {}
    slots_data = data.get("slots", [])
    if not isinstance(slots_data, list):
        return error("slots must be a list")

    # Replace all existing
    DoctorAvailability.query.filter_by(doctor_id=doctor.id).delete()
    for s in slots_data:
        slot = DoctorAvailability(
            doctor_id=doctor.id,
            day_of_week=int(s.get("day_of_week", 0)),
            start_time=s.get("start_time", "09:00"),
            end_time=s.get("end_time", "17:00"),
            slot_duration=int(s.get("slot_duration", 30)),
            is_active=s.get("is_active", True),
        )
        db.session.add(slot)
    db.session.commit()
    return success(message="Availability updated")


# ─── Doctor's appointments ───────────────────────────────────────────────────

@doctor_bp.route("/appointments", methods=["GET"])
@jwt_required()
def get_appointments():
    user = get_current_user()
    if not user or user.role != "doctor":
        return error("Access denied", 403)
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    if not doctor:
        return error("Doctor profile not found", 404)
    status_filter = request.args.get("status")
    query = Appointment.query.filter_by(doctor_id=doctor.id)
    if status_filter:
        query = query.filter_by(status=status_filter)
    appointments = query.order_by(Appointment.appointment_date.desc()).all()
    return success([a.to_dict(include_patient=True) for a in appointments])


@doctor_bp.route("/appointments/<int:appt_id>/status", methods=["PUT"])
@jwt_required()
def update_appointment_status(appt_id):
    user = get_current_user()
    if not user or user.role != "doctor":
        return error("Access denied", 403)
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    appt = Appointment.query.filter_by(id=appt_id, doctor_id=doctor.id).first()
    if not appt:
        return error("Appointment not found", 404)
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    allowed_transitions = {
        "pending": ["confirmed", "cancelled"],
        "confirmed": ["completed", "cancelled", "no_show"],
    }
    if new_status not in allowed_transitions.get(appt.status, []):
        return error(f"Cannot transition from '{appt.status}' to '{new_status}'")
    appt.status = new_status
    if new_status == "cancelled":
        appt.cancel_reason = data.get("reason", "Cancelled by doctor")
        appt.cancelled_by = "doctor"
    if data.get("notes_doctor"):
        appt.notes_doctor = data["notes_doctor"]
    db.session.commit()
    # Notify patient
    notif = Notification(
        user_id=appt.patient_id,
        title="Appointment Update",
        message=f"Your appointment on {appt.appointment_date} has been {new_status}.",
        type="appointment",
    )
    db.session.add(notif)
    db.session.commit()
    log_action("APPOINTMENT_STATUS_UPDATE", "appointment", appt_id, f"Status: {new_status}", user.id)
    return success(appt.to_dict(), "Status updated")


# ─── Doctor's dashboard stats ────────────────────────────────────────────────

@doctor_bp.route("/dashboard", methods=["GET"])
@jwt_required()
def dashboard():
    user = get_current_user()
    if not user or user.role != "doctor":
        return error("Access denied", 403)
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    if not doctor:
        return error("Doctor profile not found", 404)
    today = date.today()
    total = Appointment.query.filter_by(doctor_id=doctor.id).count()
    today_count = Appointment.query.filter_by(doctor_id=doctor.id, appointment_date=today).count()
    pending_count = Appointment.query.filter_by(doctor_id=doctor.id, status="pending").count()
    completed_count = Appointment.query.filter_by(doctor_id=doctor.id, status="completed").count()
    return success({
        "doctor": doctor.to_dict(public=False),
        "stats": {
            "total_appointments": total,
            "todays_appointments": today_count,
            "pending_appointments": pending_count,
            "completed_appointments": completed_count,
            "verification_status": doctor.verification_status,
        },
    })


# ─── Public doctor search ────────────────────────────────────────────────────

@doctor_bp.route("/search", methods=["GET"])
def search_doctors():
    specialization = request.args.get("specialization", "").strip()
    city = request.args.get("city", "").strip()
    lat = request.args.get("lat", type=float)
    lng = request.args.get("lng", type=float)
    radius_km = request.args.get("radius", 50, type=float)

    query = Doctor.query.filter_by(verification_status="verified")
    if specialization:
        query = query.filter(Doctor.specialization.ilike(f"%{specialization}%"))
    if city:
        query = query.filter(Doctor.clinic_city.ilike(f"%{city}%"))

    doctors = query.all()

    # Filter by distance if coordinates provided
    if lat and lng:
        def distance(d):
            if d.clinic_lat and d.clinic_lng:
                return _haversine(lat, lng, d.clinic_lat, d.clinic_lng)
            return float("inf")
        doctors = [d for d in doctors if distance(d) <= radius_km]
        doctors.sort(key=distance)

    return success([d.to_dict(public=True) for d in doctors])


@doctor_bp.route("/<int:doctor_id>", methods=["GET"])
def get_doctor(doctor_id):
    doctor = Doctor.query.filter_by(id=doctor_id, verification_status="verified").first()
    if not doctor:
        return error("Doctor not found", 404)
    slots = DoctorAvailability.query.filter_by(doctor_id=doctor.id, is_active=True).all()
    data = doctor.to_dict(public=True)
    data["availability"] = [s.to_dict() for s in slots]
    return success(data)


def _haversine(lat1, lon1, lat2, lon2):
    R = 6371
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))
