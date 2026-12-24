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

SOURCE = ("Lakshmi is allergic to penicillin, causing a rash. "
          "She takes Amlodipine 5 mg once daily.")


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
    return db, res, user, load_ontology("1.0.0")


def make_doc(db, res, user, text):
    doc = Document(resident_id=res.id, filename="t.txt", file_type="txt",
                   storage_path="uploads/t.txt", extracted_text=text, uploaded_by=user.id)
    db.add(doc)
    db.commit()
    return doc


def fake(reply):
    text = reply if isinstance(reply, str) else json.dumps(reply)
    return lambda prompt: text


GOOD_REPLY = {"facts": [
    {"entity_type": "Allergy", "values": {"substance": "Penicillin", "reaction": "rash"},
     "excerpt": "allergic to penicillin, causing a rash", "page": 1, "confidence": 0.95},
    {"entity_type": "Medication", "values": {"name": "Amlodipine"},
     "excerpt": "Amlodipine 5 mg once daily", "page": 1, "confidence": 0.9},
    {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg", "frequency": "once daily"},
     "excerpt": "Amlodipine 5 mg once daily", "page": 1, "confidence": 0.9},
]}


def test_T6_1_creates_unverified_candidates_with_relationship(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, SOURCE)
    run = run_extraction(db, doc, fake(GOOD_REPLY), "test-model", onto)

    assert run.status == "completed"
    rows = db.query(FactCandidate).filter_by(document_id=doc.id).all()
    assert len(rows) == 3
    assert all(r.status == "unverified" for r in rows)
    assert {r.relationship for r in rows} == {"hasAllergy", "prescribesMedication", "hasPrescription"}


def test_T6_2_excerpt_matches_source(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, SOURCE)
    run_extraction(db, doc, fake(GOOD_REPLY), "test-model", onto)

    rows = db.query(FactCandidate).filter_by(document_id=doc.id).all()
    assert all(r.excerpt_verified for r in rows)
    assert all(r.excerpt in SOURCE for r in rows)


def test_T6_3_document_with_no_facts_completes_with_zero(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, "")
    run = run_extraction(db, doc, fake(GOOD_REPLY), "test-model", onto)

    assert run.status == "completed"
    assert run.candidates_found == 0
    assert db.query(FactCandidate).count() == 0


def test_T6_4_invalid_json_fails_and_saves_nothing(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, SOURCE)
    run = run_extraction(db, doc, fake("this is not json"), "test-model", onto)

    assert run.status == "failed"
    assert run.error
    assert db.query(FactCandidate).filter_by(document_id=doc.id).count() == 0


def test_T6_5_unknown_type_is_needs_amendment(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, SOURCE)
    reply = {"facts": [{"entity_type": "SensorySupportNeed", "values": {"sensoryType": "hearing"},
                        "excerpt": "hearing loss", "confidence": 0.8}]}
    run_extraction(db, doc, fake(reply), "test-model", onto)
    row = db.query(FactCandidate).filter_by(document_id=doc.id).one()
    assert row.status == "needs_amendment"
    assert "Unknown entity type" in row.reason


def test_T6_5b_known_type_missing_required_is_rejected(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, SOURCE)
    reply = {"facts": [{"entity_type": "Medication", "values": {"form": "tablet"},
                        "excerpt": "tablet", "confidence": 0.8}]}
    run_extraction(db, doc, fake(reply), "test-model", onto)
    row = db.query(FactCandidate).filter_by(document_id=doc.id).one()
    assert row.status == "rejected"
    assert "name" in row.reason


def test_T6_5d_new_field_on_known_type_is_needs_amendment(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, SOURCE)
    reply = {"facts": [{"entity_type": "Allergy",
                        "values": {"substance": "Penicillin", "nickname": "pen"},
                        "excerpt": "allergic to penicillin", "confidence": 0.8}]}
    run_extraction(db, doc, fake(reply), "test-model", onto)
    row = db.query(FactCandidate).filter_by(document_id=doc.id).one()
    assert row.status == "needs_amendment"







def test_T6_6_running_twice_creates_no_duplicates(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, SOURCE)

    first = run_extraction(db, doc, fake(GOOD_REPLY), "test-model", onto)
    second = run_extraction(db, doc, fake(GOOD_REPLY), "test-model", onto)

    assert first.candidates_found == 3
    assert second.candidates_found == 0
    assert second.skipped_duplicates == 3
    assert db.query(FactCandidate).filter_by(document_id=doc.id).count() == 3


def test_T6_10_suggested_type_stored_but_does_not_change_status(ctx):
    db, res, user, onto = ctx
    doc = make_doc(db, res, user, SOURCE)
    reply = {"facts": [{"entity_type": "Other", "values": {"text": "Reading books"},
                        "suggested_type": "Hobby", "excerpt": "Reading books", "confidence": 0.9}]}
    run_extraction(db, doc, fake(reply), "test-model", onto)
    row = db.query(FactCandidate).filter_by(document_id=doc.id).one()
    assert row.entity_type == "Other"
    assert row.suggested_type == "Hobby"
    assert row.status == "needs_amendment"
