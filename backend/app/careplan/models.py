# app/careplan/models.py
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text

from app.auth.models import Base


class SkillVersion(Base):
    """An immutable snapshot of one skill file. Plans point to these rows, never to the file."""
    __tablename__ = "skill_versions"

    id = Column(Integer, primary_key=True)
    category = Column(String, nullable=False, index=True)
    version_label = Column(String, nullable=True)
    content = Column(Text, nullable=False)
    content_hash = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False)      # draft, approved, invalid, superseded
    validation_errors = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    approved_by = Column(Integer, nullable=True)
    approved_at = Column(DateTime, nullable=True)


class CarePlan(Base):
    __tablename__ = "care_plans"

    id = Column(Integer, primary_key=True)
    resident_id = Column(Integer, nullable=False, index=True)
    category = Column(String, nullable=False)
    status = Column(String, nullable=False, default="draft")   # draft, approved, superseded
    version_no = Column(Integer, nullable=False, default=1)
    skill_version_id = Column(Integer, nullable=False)
    skill_version_label = Column(String, nullable=True)
    skill_content_hash = Column(String, nullable=True)
    model = Column(String, nullable=True)
    generated_by = Column(Integer, nullable=False)
    generated_at = Column(DateTime, default=datetime.utcnow)
    approved_by = Column(Integer, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    warnings = Column(Text, nullable=True)          # JSON list
    conflicts = Column(Text, nullable=True)         # JSON list
    information_not_in_records = Column(Text, nullable=True)  # JSON list


class CarePlanItem(Base):
    __tablename__ = "care_plan_items"

    id = Column(Integer, primary_key=True)
    plan_id = Column(Integer, nullable=False, index=True)
    section_title = Column(String, nullable=False)
    position = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    is_suggestion = Column(Boolean, default=False)
    needs_review = Column(Boolean, default=False)
    review_note = Column(Text, nullable=True)
    source_line = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="active")   # active, rejected
    edited = Column(Boolean, default=False)
    original_text = Column(Text, nullable=True)


class CarePlanItemSource(Base):
    __tablename__ = "care_plan_item_sources"

    id = Column(Integer, primary_key=True)
    item_id = Column(Integer, nullable=False, index=True)
    fact_id = Column(Integer, nullable=False)
    document_id = Column(Integer, nullable=True)
    document_name = Column(String, nullable=True)
    document_date = Column(String, nullable=True)
    excerpt = Column(Text, nullable=True)
    fact_status = Column(String, nullable=True)
    is_historical = Column(Boolean, default=False)