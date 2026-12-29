import json
from datetime import date, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.auth.permissions import can
from app.extraction.models import ExtractionRun, FactCandidate
from app.extraction.prompt import build_prompt
from app.ontology.models import OntologyVersion  # noqa: registers tables
from app.ontology.registry import load_ontology
from app.residents.intake import (
    IntakeError, IntakeIn, create_resident_with_intake,
    intake_summary, retry_intake_extraction,
)
from app.residents.models import Resident
from app.review.models import ReviewLog  # noqa: registers tables

NOTES = "Allergy Sulfa drugs. Amlodipine 5 mg once daily, now stopped."
GOOD = {"facts": [{"entity_type": "Allergy", "values": {"substance": "Sulfa drugs"},
                   "excerpt": "Allergy Sulfa drugs", "page": 1, "confidence": 0.9}]}


def ok_model(prompt):
    return json.dumps(GOOD)


def bad_model(prompt):
    return "this is not json"


@pytest.fixture
def ctx():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(name="Nurse", email="n@test.com", password_hash="x", role="nurse")
    db.add(user)
    db.commit()
    return db, user, load_ontology("1.0.0")


def _create(db, user, onto, model, notes=NOTES):
    data = IntakeIn(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1),
                    room="12B", medical_notes=notes)
    return create_resident_with_intake(db, user, data, model, "test", onto)


def test_T18_1_notes_create_run_and_candidates_with_excerpt(ctx):
    db, user, onto = ctx
    out = _create(db, user, onto, ok_model)
    assert out["extraction"]["status"] == "completed"
    row = db.query(FactCandidate).one()
    assert row.excerpt == "Allergy Sulfa drugs"
    assert row.ontology_version == "1.0.0"
    assert row.status == "unverified"
    assert row.resident_id == out["resident_id"]


def test_T18_2_no_notes_means_no_run(ctx):
    db, user, onto = ctx
    out = _create(db, user, onto, ok_model, notes=None)
    assert out["extraction"] is None
    assert db.query(ExtractionRun).count() == 0
    assert db.query(FactCandidate).count() == 0


def test_T18_3_failed_extraction_keeps_resident_and_notes(ctx):
    db, user, onto = ctx
    out = _create(db, user, onto, bad_model)
    assert out["extraction"]["status"] == "failed"
    assert db.query(Resident).count() == 1
    assert intake_summary(db, out["resident_id"])["notes"] == NOTES
    assert db.query(FactCandidate).count() == 0


def test_T18_4_retry_adds_run_without_second_resident(ctx):
    db, user, onto = ctx
    out = _create(db, user, onto, bad_model)
    again = retry_intake_extraction(db, out["resident_id"], user, ok_model, "test", onto)
    assert again["status"] == "completed"
    assert db.query(Resident).count() == 1
    assert db.query(FactCandidate).count() == 1
    assert db.query(ExtractionRun).count() == 2


def test_T18_5_retry_with_same_notes_creates_no_duplicates(ctx):
    db, user, onto = ctx
    out = _create(db, user, onto, ok_model)
    again = retry_intake_extraction(db, out["resident_id"], user, ok_model, "test", onto)
    assert again["candidates_found"] == 0
    assert db.query(FactCandidate).count() == 1


def test_T18_6_blank_name_and_future_birth_date_are_refused():
    with pytest.raises(ValidationError, match="Full name is required"):
        IntakeIn(full_name="   ", date_of_birth=date(1946, 1, 1))
    with pytest.raises(ValidationError, match="cannot be in the future"):
        IntakeIn(full_name="A", date_of_birth=date.today() + timedelta(days=1))


def test_T18_7_prompt_does_not_treat_stopped_medicine_as_current(ctx):
    _, _, onto = ctx
    prompt = build_prompt(onto, "x")
    assert "stopped" in prompt.lower()
    assert "Medication history" in prompt


def test_T18_8_caregiver_cannot_create_or_extract():
    assert not can("caregiver", "create_resident")
    assert not can("caregiver", "extract_facts")


def test_T18_9_nothing_is_approved_or_written(ctx):
    db, user, onto = ctx
    _create(db, user, onto, ok_model)
    approved = db.query(FactCandidate).filter(
        FactCandidate.status.in_(("approved", "written"))).count()
    assert approved == 0


def test_T18_10_unknown_resident_summary_is_404(ctx):
    db, _, _ = ctx
    with pytest.raises(IntakeError) as e:
        intake_summary(db, 999)
    assert e.value.status == 404