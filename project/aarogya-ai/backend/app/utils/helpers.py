"""
Utility helpers shared across routes.
"""
from functools import wraps
from flask import request, jsonify, current_app
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
from app.models.user import User
from app.models.audit_log import AuditLog
from app import db
import os
import uuid


# ---------------------------------------------------------------------------
# Role-based JWT decorators
# ---------------------------------------------------------------------------

def roles_required(*roles):
    """Decorator: JWT must be valid AND user role must be in `roles`."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                verify_jwt_in_request()
            except Exception as e:
                return jsonify({"error": "Authentication required", "detail": str(e)}), 401
            user_id = get_jwt_identity()
            user = User.query.get(user_id)
            if not user or not user.is_active:
                return jsonify({"error": "Account not found or deactivated"}), 401
            if user.role not in roles:
                return jsonify({"error": "Insufficient permissions"}), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def get_current_user():
    """Return User object for the current JWT identity."""
    user_id = get_jwt_identity()
    return User.query.get(user_id)


# ---------------------------------------------------------------------------
# Audit logging
# ---------------------------------------------------------------------------

def log_action(action, resource_type=None, resource_id=None, details=None, user_id=None):
    try:
        log = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=request.remote_addr,
            user_agent=request.headers.get("User-Agent", "")[:500],
        )
        db.session.add(log)
        db.session.commit()
    except Exception:
        pass  # Never let logging break the main flow


# ---------------------------------------------------------------------------
# File upload helpers
# ---------------------------------------------------------------------------

def allowed_file(filename, allowed_extensions):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions


def save_file(file, subfolder, allowed_extensions):
    """Save an uploaded file, return (filename, filepath) or raise ValueError."""
    if not file or file.filename == "":
        raise ValueError("No file selected")
    if not allowed_file(file.filename, allowed_extensions):
        raise ValueError(f"File type not allowed. Allowed: {', '.join(allowed_extensions)}")
    ext = file.filename.rsplit(".", 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    upload_folder = current_app.config["UPLOAD_FOLDER"]
    dest_folder = os.path.join(upload_folder, subfolder)
    os.makedirs(dest_folder, exist_ok=True)
    filepath = os.path.join(dest_folder, unique_name)
    file.save(filepath)
    return unique_name, filepath


# ---------------------------------------------------------------------------
# Response helpers
# ---------------------------------------------------------------------------

def success(data=None, message="Success", status=200):
    resp = {"success": True, "message": message}
    if data is not None:
        resp["data"] = data
    return jsonify(resp), status


def error(message="An error occurred", status=400, details=None):
    resp = {"success": False, "error": message}
    if details:
        resp["details"] = details
    return jsonify(resp), status
