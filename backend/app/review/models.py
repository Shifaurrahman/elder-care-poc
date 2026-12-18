from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from app.auth.models import Base


class ReviewLog(Base):
    __tablename__ = "review_log"

    id = Column(Integer, primary_key=True)
    candidate_id = Column(Integer, ForeignKey("fact_candidates.id"), nullable=False)
    action = Column(String, nullable=False)       # approve | reject | edit
    old_status = Column(String, nullable=False)
    new_status = Column(String, nullable=False)
    old_values = Column(Text, nullable=True)      # JSON, edit only
    new_values = Column(Text, nullable=True)      # JSON, edit only
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    decided_at = Column(DateTime, default=datetime.utcnow, nullable=False)