from flask import Blueprint, request, send_file, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models.medical_record import MedicalRecord, RecordShare
from app.models.doctor import Doctor
from app.utils.helpers import get_current_user, success, error, log_action, save_file
import os
from datetime import date, datetime, timezone

records_bp = Blueprint("records", __name__)


@records_bp.route("/upload", methods=["POST"])
@jwt_required()
def upload_record():
    user = get_current_user()
    if not user or user.role != "patient":
        return error("Only patients can upload medical records", 403)

    if "file" not in request.files:
        return error("No file provided")

    allowed_ext = current_app.config["ALLOWED_DOC_EXTENSIONS"]
    try:
        fname, fpath = save_file(request.files["file"], "medical_records", allowed_ext)
    except ValueError as e:
        return error(str(e))

    title = request.form.get("title", "").strip()
    category = request.form.get("category", "Other").strip()
    description = request.form.get("description", "").strip()
    record_date_str = request.form.get("record_date", "")

    if not title:
        os.remove(fpath)
        return error("Title is required")
    if category not in MedicalRecord.CATEGORIES:
        category = "Other"

    record_date = None
    if record_date_str:
        try:
            record_date = date.fromisoformat(record_date_str)
        except ValueError:
            pass

    file_size = os.path.getsize(fpath)
    ext = fname.rsplit(".", 1)[1].lower()

    record = MedicalRecord(
        patient_id=user.id,
        title=title,
        category=category,
        description=description,
        file_path=fpath,
        file_name=request.files["file"].filename,
        file_type=ext,
        file_size=file_size,
        record_date=record_date,
    )
    db.session.add(record)
    db.session.commit()
    log_action("RECORD_UPLOAD", "medical_record", record.id, f"Category: {category}", user.id)
    return success(record.to_dict(), "Medical record uploaded", 201)


@records_bp.route("/my", methods=["GET"])
@jwt_required()
def my_records():
    user = get_current_user()
    if not user or user.role != "patient":
        return error("Access denied", 403)
    category = request.args.get("category")
    query = MedicalRecord.query.filter_by(patient_id=user.id, is_deleted=False)
    if category:
        query = query.filter_by(category=category)
    records = query.order_by(MedicalRecord.created_at.desc()).all()
    return success([r.to_dict() for r in records])


@records_bp.route("/<int:record_id>/download", methods=["GET"])
@jwt_required()
def download_record(record_id):
    user = get_current_user()
    record = MedicalRecord.query.get(record_id)
    if not record or record.is_deleted:
        return error("Record not found", 404)

    # Check access: patient owns it, or doctor it's shared with
    if user.role == "patient" and record.patient_id != user.id:
        log_action("RECORD_ACCESS_DENIED", "medical_record", record_id, None, user.id)
        return error("Access denied", 403)
    elif user.role == "doctor":
        doctor = Doctor.query.filter_by(user_id=user.id).first()
        share = RecordShare.query.filter_by(
            record_id=record_id, shared_with_doctor_id=doctor.id, is_active=True
        ).first()
        if not share:
            return error("Access denied", 403)
    elif user.role == "admin":
        pass  # Admin can audit but not download by default; for now allow
    else:
        return error("Access denied", 403)

    if not os.path.exists(record.file_path):
        return error("File not found on server", 404)

    log_action("RECORD_DOWNLOAD", "medical_record", record_id, None, user.id)
    return send_file(record.file_path, as_attachment=True, download_name=record.file_name)


@records_bp.route("/<int:record_id>/delete", methods=["DELETE"])
@jwt_required()
def delete_record(record_id):
    user = get_current_user()
    record = MedicalRecord.query.filter_by(id=record_id, patient_id=user.id, is_deleted=False).first()
    if not record:
        return error("Record not found or access denied", 404)
    record.is_deleted = True
    db.session.commit()
    log_action("RECORD_DELETE", "medical_record", record_id, None, user.id)
    return success(message="Record deleted")


@records_bp.route("/<int:record_id>/share", methods=["POST"])
@jwt_required()
def share_record(record_id):
    user = get_current_user()
    if not user or user.role != "patient":
        return error("Access denied", 403)
    record = MedicalRecord.query.filter_by(id=record_id, patient_id=user.id, is_deleted=False).first()
    if not record:
        return error("Record not found", 404)
    data = request.get_json(silent=True) or {}
    doctor_id = data.get("doctor_id")
    doctor = Doctor.query.filter_by(id=doctor_id, verification_status="verified").first()
    if not doctor:
        return error("Doctor not found")
    existing = RecordShare.query.filter_by(
        record_id=record_id, shared_with_doctor_id=doctor_id, is_active=True
    ).first()
    if existing:
        return error("Already shared with this doctor")
    share = RecordShare(record_id=record_id, shared_with_doctor_id=doctor_id, shared_by_patient_id=user.id)
    db.session.add(share)
    db.session.commit()
    log_action("RECORD_SHARE", "medical_record", record_id, f"Shared with doctor {doctor_id}", user.id)
    return success(share.to_dict(), "Record shared successfully")


@records_bp.route("/<int:record_id>/revoke-share/<int:doctor_id>", methods=["DELETE"])
@jwt_required()
def revoke_share(record_id, doctor_id):
    user = get_current_user()
    if not user or user.role != "patient":
        return error("Access denied", 403)
    share = RecordShare.query.filter_by(
        record_id=record_id, shared_with_doctor_id=doctor_id, shared_by_patient_id=user.id, is_active=True
    ).first()
    if not share:
        return error("Share not found", 404)
    share.is_active = False
    share.revoked_at = datetime.now(timezone.utc)
    db.session.commit()
    log_action("RECORD_REVOKE_SHARE", "medical_record", record_id, f"Revoked from doctor {doctor_id}", user.id)
    return success(message="Share revoked")


@records_bp.route("/categories", methods=["GET"])
def get_categories():
    return success(MedicalRecord.CATEGORIES)
