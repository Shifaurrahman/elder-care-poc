# tests/test_graph_evidence.py
import json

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
from app.careplan.models import CarePlan, CarePlanItem, CarePlanItemSource, SkillVersion  # noqa: F401

from app.careplan.evidence_graph import build_pack_from_rows
from app.careplan.generate import generate_draft
from app.careplan.graph_queries import GraphUnavailable
from helpers_careplan import approve_careplan_skills


def row(fid, et, value, valid_from, valid_to=None, subject=None, **kw):
    base = {
        "fact_id": str(fid),
        "entity_type": et,
        "value": value,
        "subject_key": subject,
        "frequency": None,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "excerpt": f"quote {fid}",
        "page": None,
        "document_id": 2,
        "document_name": "profile.pdf",
        "document_date": "2026-12-01",
        "effective_date": None,
        "source_kind": "upload",
        "ontology_version": "1.0.0",
    }
    base.update(kw)
    return base


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    approve_careplan_skills(session)
    return session


def test_T24_1_ended_dose_is_historical_current_is_not():
    rows = [
        row(9, "MedicationPrescription", "5 mg", "2026-12-01T00:00:00+00:00",
            "2026-12-15T00:00:00+00:00", subject="amlodipine"),
        row(14, "MedicationPrescription", "10 mg", "2026-12-15T00:00:00+00:00",
            None, subject="amlodipine"),
    ]
    pack = build_pack_from_rows(rows, 1, required_types=["MedicationPrescription"])
    by_value = {i.values["value"]: i for i in pack.items}
    assert by_value["5 mg"].is_historical is True
    assert by_value["10 mg"].is_historical is False
    assert pack.gaps == []


def test_T24_2_missing_type_is_a_gap():
    pack = build_pack_from_rows([], 1, required_types=["Allergy"])
    assert pack.gaps == ["No approved Allergy facts for this resident."]


def test_T24_3_draft_cites_graph_row_with_source_line(db):
    rows = [row(12, "MedicationPrescription", "5 mg", "2026-12-01T00:00:00+00:00",
                None, subject="amlodipine", frequency="once daily")]
    reply = json.dumps({"sections": [{"title": "Medication plan", "items": [
        {"text": "Amlodipine 5 mg once daily.", "fact_ids": [12]}]}]})
    draft = generate_draft(db, 1, "medication", lambda p: reply, "test",
                           fetch=lambda _db, rid, types: rows)
    item = draft["sections"][0]["items"][0]
    assert item["fact_ids"] == [12]
    assert item["source_line"] == "Source: profile.pdf, recorded 2026-12-01"


def test_T24_4_graph_down_stops_generation_without_model_call(db):
    calls = []

    def graph_down(_db, rid, types):
        raise GraphUnavailable("Knowledge Graph unavailable: connection refused")

    def model(prompt):
        calls.append(prompt)
        return "{}"

    with pytest.raises(GraphUnavailable):
        generate_draft(db, 1, "medication", model, "test", fetch=graph_down)
    assert calls == []


def test_T24_5_only_graph_rows_are_evidence(db):
    calls = []

    def model(prompt):
        calls.append(prompt)
        return "{}"

    draft = generate_draft(db, 1, "medication", model, "test",
                           fetch=lambda _db, rid, types: [])
    assert calls == []
    assert draft["evidence"] == []
    assert any("No approved facts" in g for g in draft["gaps"])