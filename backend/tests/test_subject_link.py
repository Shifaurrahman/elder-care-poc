import json
from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import content_hash, run_extraction
from app.ontology.registry import load_ontology
from app.residents.models import Resident
from app.review.service import _subject_for

TEXT = "Amlodipine 5 mg once daily. Amlodipine 10 mg once daily."


@pytest.fixture
def ctx():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(name="Nurse", email="n@test.com", password_hash="x", role="nurse")
    db.add(user)
    db.commit()
    res = Resident(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1), created_by=user.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="t.txt", file_type="txt",
                   storage_path="uploads/t.txt", extracted_text=TEXT, uploaded_by=user.id)
    db.add(doc)
    db.commit()
    return db, doc, load_ontology("1.2.0")


def test_T11_1_extraction_stores_medicine_as_subject(ctx):
    db, doc, onto = ctx
    reply = {"facts": [{"entity_type": "MedicationPrescription",
                        "values": {"dose": "5 mg"}, "subject": "Amlodipine",
                        "excerpt": "Amlodipine 5 mg once daily", "confidence": 0.9}]}
    run_extraction(db, doc, lambda p: json.dumps(reply), "test", onto)
    row = db.query(FactCandidate).filter_by(document_id=doc.id).one()
    assert row.subject_key == "Amlodipine"


def test_T11_2_same_dose_for_two_medicines_is_not_duplicate(ctx):
    db, doc, onto = ctx
    reply = {"facts": [
        {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg"},
         "subject": "Amlodipine", "excerpt": "Amlodipine 5 mg once daily", "confidence": 0.9},
        {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg"},
         "subject": "Metformin", "excerpt": "Amlodipine 5 mg once daily", "confidence": 0.9},
    ]}
    run = run_extraction(db, doc, lambda p: json.dumps(reply), "test", onto)
    assert run.candidates_found == 2


def test_T11_3_dose_without_medicine_is_refused_at_write(ctx):
    onto = load_ontology("1.2.0")
    c = SimpleNamespace(entity_type="MedicationPrescription", subject_key=None)
    with pytest.raises(ValueError, match="no linked medicine"):
        _subject_for(c, onto)


def test_T11_4_dose_uses_stored_medicine(ctx):
    onto = load_ontology("1.2.0")
    c = SimpleNamespace(entity_type="MedicationPrescription", subject_key="Amlodipine")
    assert _subject_for(c, onto) == "Amlodipine"


def test_T11_5_allergy_needs_no_stored_subject(ctx):
    onto = load_ontology("1.2.0")
    c = SimpleNamespace(entity_type="Allergy", subject_key=None)
    assert _subject_for(c, onto) is None