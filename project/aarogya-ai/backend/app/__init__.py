from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_cors import CORS
import os

db = SQLAlchemy()
bcrypt = Bcrypt()
login_manager = LoginManager()
jwt = JWTManager()
limiter = Limiter(key_func=get_remote_address)


def create_app(config_name="default"):
    app = Flask(__name__, static_folder=None)

    # Load config
    from config import config
    app.config.from_object(config[config_name])

    # Init extensions
    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    jwt.init_app(app)
    limiter.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    # Ensure upload directories exist
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], "medical_records"), exist_ok=True)
    os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], "doctor_docs"), exist_ok=True)
    os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], "ai_images"), exist_ok=True)

    # Register blueprints
    from app.routes.auth import auth_bp
    from app.routes.patient import patient_bp
    from app.routes.doctor import doctor_bp
    from app.routes.admin import admin_bp
    from app.routes.ai_assistant import ai_bp
    from app.routes.appointments import appointments_bp
    from app.routes.medical_records import records_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(patient_bp, url_prefix="/api/patient")
    app.register_blueprint(doctor_bp, url_prefix="/api/doctor")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    app.register_blueprint(ai_bp, url_prefix="/api/ai")
    app.register_blueprint(appointments_bp, url_prefix="/api/appointments")
    app.register_blueprint(records_bp, url_prefix="/api/records")

    # Health check
    @app.route("/api/health")
    def health():
        return {"status": "ok", "app": "AAROGYA AI", "version": "1.0.0"}

    # Create DB tables
    with app.app_context():
        from app.models import user, doctor, appointment, medical_record, consultation, audit_log
        db.create_all()
        _seed_admin(app)

    return app


def _seed_admin(app):
    """Create a default super admin if none exists."""
    from app.models.user import User
    with app.app_context():
        if not User.query.filter_by(role="admin").first():
            admin = User(
                full_name="Super Admin",
                email="admin@aarogya.ai",
                role="admin",
            )
            admin.set_password("Admin@1234")
            db.session.add(admin)
            db.session.commit()
            print("[AAROGYA AI] Default admin created: admin@aarogya.ai / Admin@1234")
