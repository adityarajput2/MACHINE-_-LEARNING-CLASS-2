from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity
from app import db, limiter
from app.models.user import User
from app.models.doctor import Doctor
from app.models.notification import Notification
from app.utils.helpers import log_action, success, error
from datetime import datetime, timezone
import re

auth_bp = Blueprint("auth", __name__)


def validate_email(email):
    return re.match(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$", email)


def validate_password(password):
    if len(password) < 8:
        return "Password must be at least 8 characters"
    if not re.search(r"[A-Z]", password):
        return "Password must contain at least one uppercase letter"
    if not re.search(r"[0-9]", password):
        return "Password must contain at least one number"
    return None


# ─── Register ───────────────────────────────────────────────────────────────

@auth_bp.route("/register", methods=["POST"])
@limiter.limit("10 per hour")
def register():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = data.get("role", "patient")

    # Validation
    if not full_name:
        return error("Full name is required")
    if not validate_email(email):
        return error("Invalid email address")
    pwd_err = validate_password(password)
    if pwd_err:
        return error(pwd_err)
    if role not in ("patient", "doctor"):
        return error("Invalid role")
    if User.query.filter_by(email=email).first():
        return error("An account with this email already exists")

    user = User(full_name=full_name, email=email, role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()  # get user.id

    # If doctor, create pending doctor profile
    if role == "doctor":
        specialization = (data.get("specialization") or "General Physician").strip()
        qualification = (data.get("qualification") or "").strip()
        reg_number = (data.get("medical_reg_number") or "").strip()
        if not qualification or not reg_number:
            db.session.rollback()
            return error("Qualification and medical registration number are required for doctors")
        doctor = Doctor(
            user_id=user.id,
            specialization=specialization,
            qualification=qualification,
            medical_reg_number=reg_number,
            verification_status="pending",
        )
        db.session.add(doctor)

    # Welcome notification
    notif = Notification(
        user_id=user.id,
        title="Welcome to AAROGYA AI! 🎉",
        message=f"Hello {full_name}, your account has been created successfully. "
                + ("Your doctor profile is pending verification." if role == "doctor" else "Start exploring your health dashboard."),
        type="success",
    )
    db.session.add(notif)
    db.session.commit()

    log_action("USER_REGISTER", "user", user.id, f"Role: {role}", user.id)
    access_token = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)

    return success({
        "user": user.to_dict(),
        "access_token": access_token,
        "refresh_token": refresh_token,
    }, "Account created successfully", 201)


# ─── Login ───────────────────────────────────────────────────────────────────

@auth_bp.route("/login", methods=["POST"])
@limiter.limit("20 per hour")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return error("Email and password are required")

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        log_action("LOGIN_FAILED", "user", None, f"Email: {email}")
        return error("Invalid email or password", 401)
    if not user.is_active:
        return error("Your account has been deactivated. Please contact support.", 403)

    user.last_login = datetime.now(timezone.utc)
    db.session.commit()

    log_action("USER_LOGIN", "user", user.id, None, user.id)
    access_token = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)

    # Include doctor profile if applicable
    extra = {}
    if user.role == "doctor" and user.doctor_profile:
        extra["doctor_profile"] = user.doctor_profile[0].to_dict(public=False)

    return success({
        "user": user.to_dict(),
        "access_token": access_token,
        "refresh_token": refresh_token,
        **extra,
    }, "Login successful")


# ─── Refresh token ────────────────────────────────────────────────────────────

@auth_bp.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    user_id = get_jwt_identity()
    access_token = create_access_token(identity=user_id)
    return success({"access_token": access_token})


# ─── Get current user ────────────────────────────────────────────────────────

@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def me():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    if not user:
        return error("User not found", 404)
    data = user.to_dict()
    if user.role == "doctor" and user.doctor_profile:
        data["doctor_profile"] = user.doctor_profile[0].to_dict(public=False)
    return success(data)


# ─── Update profile ──────────────────────────────────────────────────────────

@auth_bp.route("/profile", methods=["PUT"])
@jwt_required()
def update_profile():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    if not user:
        return error("User not found", 404)
    data = request.get_json(silent=True) or {}
    allowed = ["full_name", "phone", "date_of_birth", "gender", "blood_group",
               "address", "city", "state", "country"]
    for field in allowed:
        if field in data:
            if field == "date_of_birth" and data[field]:
                try:
                    from datetime import date
                    user.date_of_birth = date.fromisoformat(data[field])
                except ValueError:
                    return error("Invalid date format for date_of_birth (use YYYY-MM-DD)")
            else:
                setattr(user, field, data[field])
    db.session.commit()
    log_action("PROFILE_UPDATE", "user", user.id, None, user.id)
    return success(user.to_dict(), "Profile updated successfully")


# ─── Change password ─────────────────────────────────────────────────────────

@auth_bp.route("/change-password", methods=["POST"])
@jwt_required()
@limiter.limit("5 per hour")
def change_password():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    data = request.get_json(silent=True) or {}
    current = data.get("current_password", "")
    new_pwd = data.get("new_password", "")

    if not user.check_password(current):
        return error("Current password is incorrect", 401)
    err = validate_password(new_pwd)
    if err:
        return error(err)
    user.set_password(new_pwd)
    db.session.commit()
    log_action("PASSWORD_CHANGE", "user", user.id, None, user.id)
    return success(message="Password changed successfully")
