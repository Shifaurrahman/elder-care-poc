# tests/test_skill_driven.py
import json
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User  # noqa: F401
from app.residents.models import Resident  # noqa: F401
from app.documents.models import Document  # noqa: F401
from app.extraction.models import FactCandidate, ExtractionRun  # noqa: F401
from app.review.models import ReviewLog  # noqa: F401
from app.ontology import models as ontology_models  # noqa: F401
from app.careplan.models import SkillVersion, CarePlan, CarePlanItem, CarePlanItemSource  # noqa: F401
from app.careplan.generate import generate_draft
from app.careplan.service import SkillError
from app.careplan.skills import parse_sources, types_for_retrieval, validate

from helpers_careplan import approve_careplan_skills

SOCIAL = """Version: 1.0

# Social and emotional plan

## Objective
Describe recorded social interests.

## Information to retrieve
- Primary: Hobby (interests)
- Primary: Appointment (visits)

## Rules
- Describe only recorded facts.

## Source requirements
Every line shows its source.

## Flags for review
- No social interest is recorded.
"""


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine)()
    return s


def _row(fid, et, value):
    return {"fact_id": str(fid), "entity_type": et, "value": value, "subject_key": None,
            "frequency": None, "valid_from": "2026-12-01T00:00:00+00:00", "valid_to": None,
            "excerpt": f"quote {fid}", "page": None, "document_id": 2,
            "document_name": "profile.pdf", "document_date": "2026-12-01",
            "effective_date": None, "source_kind": "upload", "ontology_version": "1.0.0"}


def test_T25_1_types_are_read_from_the_file():
    types = types_for_retrieval(SOCIAL)
    assert types == ["Hobby", "Appointment"]
    assert [s["role"] for s in parse_sources(SOCIAL)] == ["primary", "primary"]


def test_T25_2_unknown_type_makes_the_file_invalid():
    _, errors = validate(SOCIAL, known_types={"Allergy"})
    assert any("Unknown ontology type" in e and "Hobby" in e for e in errors)


def test_T25_3_category_needs_a_primary_type():
    text = SOCIAL.replace("- Primary: Hobby (interests)\n- Primary: Appointment (visits)",
                          "- Constraint: Allergy")
    _, errors = validate(text, known_types={"Allergy"})
    assert any("at least one 'Primary:'" in e for e in errors)


def test_T25_4_new_category_generates_from_the_file_alone(db):
    approve_careplan_skills(db, category="social_emotional", skill_text=SOCIAL)
    rows = [_row(5, "Hobby", "Knitting")]
    reply = json.dumps({"sections": [{"title": "Social and emotional plan", "items": [
        {"text": "Enjoys knitting.", "fact_ids": [5]}]}]})
    draft = generate_draft(db, 1, "social_emotional", lambda p: reply, "test",
                           fetch=lambda _db, rid, types: rows)
    assert draft["title"] == "Social and emotional plan"
    assert draft["sections"][0]["items"][0]["fact_ids"] == [5]


def test_T25_5_missing_types_in_active_ontology_become_a_gap(db):
    approve_careplan_skills(db, category="social_emotional", skill_text=SOCIAL)
    draft = generate_draft(db, 1, "social_emotional", lambda p: "{}", "test",
                           fetch=lambda _db, rid, types: [])
    assert any("Hobby is not in the active ontology" in g for g in draft["gaps"])


def test_T25_6_shared_rules_are_sent_to_the_model(db):
    approve_careplan_skills(db)
    calls = []

    def model(prompt):
        calls.append(prompt)
        return json.dumps({"sections": []})

    generate_draft(db, 1, "medication", model, "test",
                   fetch=lambda _db, rid, types: [_row(1, "MedicationPrescription", "5 mg")])
    assert "Use only recorded facts." in calls[0]
    assert "Every point has a source." in calls[0]


def test_T25_7_generation_needs_the_shared_files(db):
    approve_careplan_skills(db, shared=False)
    with pytest.raises(SkillError) as e:
        generate_draft(db, 1, "medication", lambda p: "{}", "test",
                       fetch=lambda _db, rid, types: [])
    assert e.value.status == 409


def test_T25_8_shared_file_cannot_be_generated_as_a_category(db):
    approve_careplan_skills(db)
    with pytest.raises(SkillError) as e:
        generate_draft(db, 1, "general_instructions", lambda p: "{}", "test",
                       fetch=lambda _db, rid, types: [])
    assert e.value.status == 422