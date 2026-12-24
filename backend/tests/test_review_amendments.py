import json
import shutil
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import run_extraction
from app.ontology import amendments as amend
from app.ontology.amendments import AmendmentError
from app.ontology.models import OntologyAmendment
from app.ontology.registry import ONTOLOGY_DIR, load_ontology, ontology_file
from app.residents.models import Resident
from app.review import service as review
from app.review.service import ReviewError

TEXT = "Hearing loss noted. Age 68. Previous occupation Bank officer."

REPLY = {"facts": [
    {"entity_type": "SensorySupportNeed", "values": {"sensoryType": "hearing"},
     "excerpt": "Hearing loss noted", "page": 1, "confidence": 0.8},
    {"entity_type": "Other", "values": {"text": "Hearing loss"}, "suggested_type": "Allergy",
     "excerpt": "Hearing loss noted", "page": 1, "confidence": 0.7},
    {"entity_type": "Other", "values": {"text": "Age 68"}, "suggested_type": "Age",
     "excerpt": "Age 68", "page": 1, "confidence": 0.95},
    {"entity_type": "Other", "values": {"text": "Bank officer"}, "suggested_type": "Occupation",
     "excerpt": "Previous occupation Bank officer", "page": 1, "confidence": 0.95},
]}


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("ONTOLOGY_VERSION", "1.0.0")
    shutil.copy(ontology_file("1.0.0", ONTOLOGY_DIR), ontology_file("1.0.0", tmp_path))
    onto = load_ontology("1.0.0", tmp_path)

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    manager = User(name="Manager", email="m@test.com", password_hash="x", role="manager")
    nurse = User(name="Nurse", email="n@test.com", password_hash="x", role="nurse")
    db.add_all([manager, nurse])
    db.commit()
    res = Resident(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1), created_by=manager.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="profile.txt", file_type="txt",
                   storage_path="uploads/profile.txt", extracted_text=TEXT, uploaded_by=nurse.id)
    db.add(doc)
    db.commit()

    run_extraction(db, doc, lambda p: json.dumps(REPLY), "test-model", onto, requested_by=nurse.id)
    return db, manager, nurse, doc, tmp_path, onto


def _row(db, doc, entity_type, suggested=None):
    return next(r for r in db.query(FactCandidate).filter_by(document_id=doc.id).all()
                if r.entity_type == entity_type and (suggested is None or r.suggested_type == suggested))


def _proposal(db, key):
    return db.query(OntologyAmendment).filter_by(suggested_type=key).one()


def test_T9_14_accepted_concept_can_be_proposed(ctx):
    db, manager, nurse, doc, tmp, onto = ctx
    row = _row(db, doc, "SensorySupportNeed")
    review.accept_amendment(db, row.id, nurse)
    assert _row(db, doc, "SensorySupportNeed").status == "amendment_accepted"

    amend.propose(db, nurse, directory=tmp)
    assert _proposal(db, "SensorySupportNeed").status == "pending"


def test_T9_15_needs_amendment_fact_can_be_rejected(ctx):
    db, manager, nurse, doc, tmp, onto = ctx
    row = _row(db, doc, "SensorySupportNeed")
    review.reject_candidate(db, row.id, nurse)
    assert _row(db, doc, "SensorySupportNeed").status == "rejected"


def test_T9_16_wrong_label_changed_to_existing_type(ctx):
    db, manager, nurse, doc, tmp, onto = ctx
    row = _row(db, doc, "Other", suggested="Allergy")
    result = review.reclassify(db, row.id, "Allergy", {"substance": "Hearing loss"}, nurse, onto)

    assert result["entity_type"] == "Allergy"
    assert result["relationship"] == "hasAllergy"
    assert result["status"] == "unverified"
    db.refresh(row)
    assert row.entity_type == "Allergy"


def test_T9_17_reclassify_with_invalid_values_refused(ctx):
    db, manager, nurse, doc, tmp, onto = ctx
    row = _row(db, doc, "Other", suggested="Allergy")
    with pytest.raises(ReviewError) as e:
        review.reclassify(db, row.id, "Allergy", {"reaction": "mild"}, nurse, onto)
    assert e.value.status == 422
    assert "substance" in e.value.detail
    db.refresh(row)
    assert row.entity_type == "Other"


def test_T9_18_amendment_fact_cannot_be_approved(ctx):
    db, manager, nurse, doc, tmp, onto = ctx
    row = _row(db, doc, "SensorySupportNeed")
    with pytest.raises(ReviewError) as e:
        review.approve_candidate(db, row.id, nurse)
    assert e.value.status == 409


def test_T9_19_age_can_never_be_approved_as_type(ctx):
    db, manager, nurse, doc, tmp, onto = ctx
    amend.propose(db, nurse, directory=tmp)
    with pytest.raises(AmendmentError) as e:
        amend.approve(db, _proposal(db, "Age"), manager,
                      overrides={"policy_override": True}, directory=tmp)
    assert e.value.status == 422
    assert not ontology_file("1.1.0", tmp).exists()


def test_T9_20_occupation_needs_policy_override(ctx):
    db, manager, nurse, doc, tmp, onto = ctx
    amend.propose(db, nurse, directory=tmp)
    with pytest.raises(AmendmentError) as e:
        amend.approve(db, _proposal(db, "Occupation"), manager, directory=tmp)
    assert e.value.status == 422
    assert "override" in e.value.detail.lower()


def test_T9_21_override_approval_writes_required_fields(ctx):
    db, manager, nurse, doc, tmp, onto = ctx
    amend.propose(db, nurse, directory=tmp)
    new = amend.approve(db, _proposal(db, "Occupation"), manager,
                        overrides={"policy_override": True, "required": ["text"]},
                        directory=tmp)

    assert new == "1.1.0"
    written = load_ontology("1.1.0", tmp)
    assert written["requiredFields"]["Occupation"] == ["text"]