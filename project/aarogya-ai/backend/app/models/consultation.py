from app import db
from datetime import datetime, timezone


class Consultation(db.Model):
    """AI-assisted consultation session."""
    __tablename__ = "consultations"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(255), nullable=True)
    symptoms = db.Column(db.Text, nullable=True)
    image_path = db.Column(db.String(500), nullable=True)
    image_analysis = db.Column(db.Text, nullable=True)
    ai_summary = db.Column(db.Text, nullable=True)
    is_emergency = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    messages = db.relationship("ConsultationMessage", backref="consultation",
                               lazy=True, cascade="all, delete-orphan",
                               order_by="ConsultationMessage.created_at")

    def to_dict(self, include_messages=False):
        data = {
            "id": self.id,
            "patient_id": self.patient_id,
            "title": self.title,
            "symptoms": self.symptoms,
            "has_image": bool(self.image_path),
            "ai_summary": self.ai_summary,
            "is_emergency": self.is_emergency,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_messages:
            data["messages"] = [m.to_dict() for m in self.messages]
        return data


class ConsultationMessage(db.Model):
    __tablename__ = "consultation_messages"

    id = db.Column(db.Integer, primary_key=True)
    consultation_id = db.Column(db.Integer, db.ForeignKey("consultations.id"), nullable=False)
    role = db.Column(db.String(10), nullable=False)   # user | assistant
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "consultation_id": self.consultation_id,
            "role": self.role,
            "content": self.content,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
