from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models.doctor import Doctor, DoctorAvailability
from app.models.appointment import Appointment
from app.models.notification import Notification
from app.utils.helpers import get_current_user, success, error, log_action
from datetime import date, datetime, timedelta, timezone

appointments_bp = Blueprint("appointments", __name__)

DAY_MAP = {0: "Monday", 1: "Tuesday", 2: "Wednesday", 3: "Thursday",
           4: "Friday", 5: "Saturday", 6: "Sunday"}


@appointments_bp.route("/book", methods=["POST"])
@jwt_required()
def book_appointment():
    user = get_current_user()
    if not user or user.role != "patient":
        return error("Only patients can book appointments", 403)

    data = request.get_json(silent=True) or {}
    doctor_id = data.get("doctor_id")
    appt_date_str = data.get("appointment_date")
    appt_time = data.get("appointment_time")
    consultation_type = data.get("consultation_type", "in_person")
    chief_complaint = data.get("chief_complaint", "")

    if not all([doctor_id, appt_date_str, appt_time]):
        return error("doctor_id, appointment_date and appointment_time are required")

    doctor = Doctor.query.filter_by(id=doctor_id, verification_status="verified").first()
    if not doctor:
        return error("Doctor not found or not verified")

    try:
        appt_date = date.fromisoformat(appt_date_str)
    except ValueError:
        return error("Invalid date format (use YYYY-MM-DD)")

    if appt_date < date.today():
        return error("Appointment date cannot be in the past")

    # Check doctor availability for this day
    day_of_week = appt_date.weekday()  # 0=Mon
    availability = DoctorAvailability.query.filter_by(
        doctor_id=doctor_id, day_of_week=day_of_week, is_active=True
    ).first()
    if not availability:
        return error(f"Doctor is not available on {DAY_MAP.get(day_of_week, str(day_of_week))}")

    # Check if slot within working hours
    start = _time_to_minutes(availability.start_time)
    end = _time_to_minutes(availability.end_time)
    requested = _time_to_minutes(appt_time)
    if not (start <= requested < end):
        return error(f"Requested time is outside doctor's working hours ({availability.start_time}–{availability.end_time})")

    # Check double booking (same doctor, date, time)
    existing = Appointment.query.filter_by(
        doctor_id=doctor_id, appointment_date=appt_date, appointment_time=appt_time
    ).filter(Appointment.status.in_(["pending", "confirmed"])).first()
    if existing:
        return error("This time slot is already booked. Please choose another time.")

    appt = Appointment(
        patient_id=user.id,
        doctor_id=doctor_id,
        appointment_date=appt_date,
        appointment_time=appt_time,
        duration_minutes=availability.slot_duration,
        consultation_type=consultation_type,
        chief_complaint=chief_complaint,
        status="pending",
        fee_amount=doctor.consultation_fee,
    )
    db.session.add(appt)
    db.session.flush()

    # Notify doctor
    notif_doctor = Notification(
        user_id=doctor.user_id,
        title="New Appointment Request",
        message=f"{user.full_name} has requested an appointment on {appt_date} at {appt_time}.",
        type="appointment",
    )
    # Notify patient
    notif_patient = Notification(
        user_id=user.id,
        title="Appointment Booked",
        message=f"Your appointment with Dr. {doctor.user.full_name} on {appt_date} at {appt_time} is pending confirmation.",
        type="appointment",
    )
    db.session.add_all([notif_doctor, notif_patient])
    db.session.commit()
    log_action("APPOINTMENT_BOOK", "appointment", appt.id, f"Doctor: {doctor_id}", user.id)
    return success(appt.to_dict(include_doctor=True), "Appointment booked successfully", 201)


@appointments_bp.route("/my", methods=["GET"])
@jwt_required()
def my_appointments():
    user = get_current_user()
    if user.role == "patient":
        appts = Appointment.query.filter_by(patient_id=user.id).order_by(
            Appointment.appointment_date.desc()).all()
        return success([a.to_dict(include_doctor=True) for a in appts])
    elif user.role == "doctor":
        doctor = Doctor.query.filter_by(user_id=user.id).first()
        appts = Appointment.query.filter_by(doctor_id=doctor.id).order_by(
            Appointment.appointment_date.desc()).all()
        return success([a.to_dict(include_patient=True) for a in appts])
    return error("Access denied", 403)


@appointments_bp.route("/<int:appt_id>/cancel", methods=["POST"])
@jwt_required()
def cancel_appointment(appt_id):
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    reason = data.get("reason", "No reason provided")

    if user.role == "patient":
        appt = Appointment.query.filter_by(id=appt_id, patient_id=user.id).first()
    elif user.role == "doctor":
        doctor = Doctor.query.filter_by(user_id=user.id).first()
        appt = Appointment.query.filter_by(id=appt_id, doctor_id=doctor.id).first()
    else:
        return error("Access denied", 403)

    if not appt:
        return error("Appointment not found", 404)
    if appt.status in ("completed", "cancelled"):
        return error(f"Cannot cancel an appointment with status '{appt.status}'")

    appt.status = "cancelled"
    appt.cancel_reason = reason
    appt.cancelled_by = user.role
    db.session.commit()

    # Notify the other party
    target_id = appt.doctor.user_id if user.role == "patient" else appt.patient_id
    notif = Notification(
        user_id=target_id,
        title="Appointment Cancelled",
        message=f"Appointment on {appt.appointment_date} at {appt.appointment_time} was cancelled. Reason: {reason}",
        type="warning",
    )
    db.session.add(notif)
    db.session.commit()
    log_action("APPOINTMENT_CANCEL", "appointment", appt_id, f"By: {user.role}", user.id)
    return success(appt.to_dict(), "Appointment cancelled")


@appointments_bp.route("/available-slots", methods=["GET"])
def available_slots():
    doctor_id = request.args.get("doctor_id", type=int)
    date_str = request.args.get("date")
    if not doctor_id or not date_str:
        return error("doctor_id and date are required")
    try:
        appt_date = date.fromisoformat(date_str)
    except ValueError:
        return error("Invalid date format")
    if appt_date < date.today():
        return error("Date is in the past")

    day_of_week = appt_date.weekday()
    availability = DoctorAvailability.query.filter_by(
        doctor_id=doctor_id, day_of_week=day_of_week, is_active=True
    ).first()
    if not availability:
        return success([], "Doctor not available on this day")

    # Generate all slots
    slots = _generate_slots(availability.start_time, availability.end_time, availability.slot_duration)

    # Remove booked ones
    booked = set(
        a.appointment_time for a in
        Appointment.query.filter_by(doctor_id=doctor_id, appointment_date=appt_date)
        .filter(Appointment.status.in_(["pending", "confirmed"])).all()
    )
    available = [s for s in slots if s not in booked]
    return success({"date": date_str, "slots": available, "booked": list(booked)})


def _time_to_minutes(t):
    h, m = map(int, t.split(":"))
    return h * 60 + m


def _minutes_to_time(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def _generate_slots(start, end, duration):
    slots = []
    t = _time_to_minutes(start)
    e = _time_to_minutes(end)
    while t + duration <= e:
        slots.append(_minutes_to_time(t))
        t += duration
    return slots
