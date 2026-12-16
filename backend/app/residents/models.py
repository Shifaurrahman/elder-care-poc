from datetime import datetime
from sqlalchemy import Column, Integer, String, Date, Text, DateTime, ForeignKey
from app.auth.models import Base


class Resident(Base):
    __tablename__ = "residents"

    id = Column(Integer, primary_key=True)
    full_name = Column(String, nullable=False)
    date_of_birth = Column(Date, nullable=False)
    room = Column(String, nullable=True)
    medical_notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)