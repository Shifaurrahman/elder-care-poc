import json
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.careplan.generate import NO_INFO, _source_line, generate_draft
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import run_extraction
from app.ontology.registry import load_ontology
from app.residents.models import Resident
from app.review.models import ReviewLog  # noqa: registers the table
from helpers_careplan import approve_careplan_skills

TEXT = "Allergy Sulfa drugs. Amlodipine 5 mg once daily."
REPLY = {"facts": [
    {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg"},
     "subject": "Amlodipine", "excerpt": "Amlodipine 5 mg once daily",
     "confidence": 0.9, "page": 2},
]}


@pytest.fixture
def ctx():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(name="N", email="n@t.com", password_hash="x", role="nurse")
    db.add(user)
    db.commit()
    res = Resident(full_name="Test Elder", date_of_birth=date(1950, 5, 10), created_by=user.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="profile.pdf", file_type="pdf",
                   storage_path="uploads/p.pdf", extracted_text=TEXT,
                   uploaded_by=user.id, document_date="2026-12-01")
    db.add(doc)
    db.commit()
    run_extraction(db, doc, lambda p: json.dumps(REPLY), "test",
                   load_ontology("1.0.0"), requested_by=user.id)
    for row in db.query(FactCandidate).all():
        row.status = "approved"
    approve_careplan_skills(db)
    return db, res


def test_T22_1_source_line_has_file_page_and_date(ctx):
    db, res = ctx
    ev = {1: {"document_name": "profile.pdf", "page": 2, "document_date": "2026-12-01"}}
    line = _source_line({"fact_ids": [1]}, ev)
    assert line == "Source: profile.pdf, page 2, recorded 2026-12-01"


def test_T22_2_page_is_optional_for_intake_notes(ctx):
    ev = {1: {"document_name": "Intake notes (typed)", "page": None,
              "document_date": None}}
    line = _source_line({"fact_ids": [1]}, ev)
    assert line == "Source: Intake notes (typed), date not recorded"


def test_T22_3_bullet_without_source_is_kept_and_flagged(ctx):
    db, res = ctx
    reply = json.dumps({"sections": [{"title": "Medication plan", "items": [
        {"text": "Takes a medicine not in the evidence.", "fact_ids": []}]}]})
    draft = generate_draft(db, res.id, "medication", lambda p: reply, "test")
    item = draft["sections"][0]["items"][0]
    assert item["text"].startswith("Takes a medicine")
    assert item["needs_review"] is True
    assert item["source_line"] == "Source: none (needs review)"


def test_T22_4_empty_section_has_placeholder_text(ctx):
    db, res = ctx
    reply = json.dumps({"sections": [{"title": "Medication plan", "items": []}]})
    draft = generate_draft(db, res.id, "medication", lambda p: reply, "test")
    assert draft["sections"][0]["empty_text"] == NO_INFO


def test_T22_5_draft_has_plan_fields_and_missing_info_list(ctx):
    db, res = ctx
    reply = json.dumps({"sections": [{"title": "Medication plan", "items": [
        {"text": "Amlodipine 5 mg once daily.", "fact_ids": [1]}]}], "gaps": ["No review date recorded."]})
    draft = generate_draft(db, res.id, "medication", lambda p: reply, "test")
    assert draft["skill_version_label"] == "1.0"
    assert draft["information_not_in_records"] == draft["gaps"]
    assert "No review date recorded." in draft["information_not_in_records"]
    assert draft["sections"][0]["items"][0]["source_line"].startswith("Source: profile.pdf")