from datetime import datetime
from sqlalchemy import (Column, Integer, String, Text, DateTime, Float, Boolean,
                        ForeignKey, UniqueConstraint)
from app.auth.models import Base


class ExtractionRun(Base):
    __tablename__ = "extraction_runs"

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    requested_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    model = Column(String, nullable=False)
    ontology_version = Column(String, nullable=False)
    status = Column(String, nullable=False)  # processing | completed | failed
    error = Column(Text, nullable=True)
    candidates_found = Column(Integer, default=0, nullable=False)
    skipped_duplicates = Column(Integer, default=0, nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)


class FactCandidate(Base):
    __tablename__ = "fact_candidates"
    __table_args__ = (
        UniqueConstraint("document_id", "content_hash", name="uq_candidate_per_document"),
    )

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    resident_id = Column(Integer, ForeignKey("residents.id"), nullable=False)
    extraction_run_id = Column(Integer, ForeignKey("extraction_runs.id"), nullable=False)
    entity_type = Column(String, nullable=False)
    suggested_type = Column(String, nullable=True)
    subject_key = Column(String, nullable=True)
    relationship = Column(String, nullable=True)
    values_json = Column(Text, nullable=False)
    excerpt = Column(Text, nullable=True)
    excerpt_verified = Column(Boolean, default=False, nullable=False)
    page = Column(Integer, nullable=True)
    confidence = Column(Float, nullable=True)
    # unverified | rejected | needs_amendment | approved | written
    status = Column(String, nullable=False)
    reason = Column(Text, nullable=True)
    content_hash = Column(String, nullable=False)
    ontology_version = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    effective_date = Column(String, nullable=True)
    
    