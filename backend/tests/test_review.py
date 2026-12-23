import json
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.residents.models import Resident
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import run_extraction
from app.ontology.registry import load_ontology
from app.review.models import ReviewLog
from app.review.service import edit_candidate, ReviewError

REPLY = {"facts": [
    {"entity_type": "Medication", "values": {"name": "Amlodipine"},
     "excerpt": "Amlodipine 5 mg, once daily", "page": 1, "confidence": 0.95},
    {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg", "frequency": "once daily"},
     "excerpt": "Amlodipine 5 mg, once daily", "page": 1, "confidence": 0.95},
    {"entity_type": "Allergy", "values": {"substance": "Sulfa drugs"},
     "excerpt": "Allergy Sulfa drugs", "page": 1, "confidence": 0.95},
    {"entity_type": "Other", "values": {"text": "Reading books"}, "suggested_type": "Hobby",
     "excerpt": "Reading books", "page": 1, "confidence": 0.9},
]}


@pytest.fixture
def ctx():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    user = User(name="Nurse", email="nurse@test.com", password_hash="x", role="nurse")
    db.add(user)
    db.commit()
    res = Resident(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1), created_by=user.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="t.txt", file_type="txt",
                   storage_path="uploads/t.txt", uploaded_by=user.id,
                   extracted_text="Amlodipine 5 mg, once daily. Allergy Sulfa drugs. Reading books.")
    db.add(doc)
    db.commit()

    onto = load_ontology("1.0.0")
    run_extraction(db, doc, lambda prompt: json.dumps(REPLY), "test-model", onto, requested_by=user.id)
    rows = {r.entity_type: r for r in db.query(FactCandidate).filter_by(document_id=doc.id).all()}
    return db, user, onto, rows


def test_T7b_1_edit_dose_keeps_status_unverified(ctx):
    db, user, onto, rows = ctx
    rx = rows["MedicationPrescription"]
    edit_candidate(db, rx.id, {"dose": "10 mg", "frequency": "once daily"}, user, onto)
    db.refresh(rx)
    assert rx.status == "unverified"
    assert json.loads(rx.values_json)["dose"] == "10 mg"


def test_T7b_2_unknown_field_refused_and_values_unchanged(ctx):
    db, user, onto, rows = ctx
    rx = rows["MedicationPrescription"]
    with pytest.raises(ReviewError) as e:
        edit_candidate(db, rx.id, {"dose": "5 mg", "nickname": "amlo"}, user, onto)
    assert e.value.status == 422
    db.refresh(rx)
    assert json.loads(rx.values_json)["dose"] == "5 mg"


def test_T7b_3_missing_required_field_refused(ctx):
    db, user, onto, rows = ctx
    med = rows["Medication"]
    with pytest.raises(ReviewError) as e:
        edit_candidate(db, med.id, {"form": "tablet"}, user, onto)
    assert e.value.status == 422
    assert "name" in e.value.detail


def test_T7b_4_excerpt_unchanged_after_edit(ctx):
    db, user, onto, rows = ctx
    rx = rows["MedicationPrescription"]
    before = (rx.excerpt, rx.excerpt_verified)
    edit_candidate(db, rx.id, {"dose": "10 mg", "frequency": "once daily"}, user, onto)
    db.refresh(rx)
    assert (rx.excerpt, rx.excerpt_verified) == before


def test_T7b_5_edit_logged_with_old_and_new_values(ctx):
    db, user, onto, rows = ctx
    rx = rows["MedicationPrescription"]
    edit_candidate(db, rx.id, {"dose": "10 mg", "frequency": "once daily"}, user, onto)
    logs = db.query(ReviewLog).filter_by(candidate_id=rx.id, action="edit").all()
    assert len(logs) == 1
    assert json.loads(logs[0].old_values)["dose"] == "5 mg"
    assert json.loads(logs[0].new_values)["dose"] == "10 mg"
    assert logs[0].decided_by == user.id


def test_T7b_6_approved_fact_cannot_be_edited(ctx):
    db, user, onto, rows = ctx
    rx = rows["MedicationPrescription"]
    rx.status = "approved"
    db.commit()
    with pytest.raises(ReviewError) as e:
        edit_candidate(db, rx.id, {"dose": "10 mg", "frequency": "once daily"}, user, onto)
    assert e.value.status == 409


def test_T7b_7_other_fact_cannot_be_edited(ctx):
    db, user, onto, rows = ctx
    with pytest.raises(ReviewError) as e:
        edit_candidate(db, rows["Other"].id, {"text": "Knitting"}, user, onto)
    assert e.value.status == 409


def test_T7b_8_no_change_is_refused(ctx):
    db, user, onto, rows = ctx
    rx = rows["MedicationPrescription"]
    with pytest.raises(ReviewError) as e:
        edit_candidate(db, rx.id, {"dose": "5 mg", "frequency": "once daily"}, user, onto)
    assert e.value.status == 422


def test_T7b_9_edit_that_duplicates_another_fact_is_refused(ctx):
    db, user, onto, rows = ctx
    from app.documents.models import Document as Doc
    doc = db.get(Doc, rows["MedicationPrescription"].document_id)
    second = {"facts": [{"entity_type": "MedicationPrescription",
                         "values": {"dose": "10 mg", "frequency": "once daily"},
                         "excerpt": "Amlodipine 10 mg once daily", "page": 1, "confidence": 0.9}]}
    run_extraction(db, doc, lambda prompt: json.dumps(second), "test-model", onto)

    rx = rows["MedicationPrescription"]
    with pytest.raises(ReviewError) as e:
        edit_candidate(db, rx.id, {"dose": "10 mg", "frequency": "once daily"}, user, onto)
    assert e.value.status == 409