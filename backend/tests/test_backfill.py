import json
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.auth.permissions import can
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import run_extraction
from app.graph import backfill
from app.ontology.registry import load_ontology
from app.residents.models import Resident

TEXT = "Allergy Penicillin. Amlodipine 5 mg once daily."
REPLY = {"facts": [
    {"entity_type": "Allergy", "values": {"substance": "Penicillin"},
     "excerpt": "Allergy Penicillin", "confidence": 0.9},
    {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg"},
     "subject": "Amlodipine", "excerpt": "Amlodipine 5 mg once daily", "confidence": 0.9},
]}


def fake_write(db, c, label_prefix=""):
    """Stands in for Neo4j. Refuses a dose with no linked medicine, like the real writer."""
    if c.entity_type == "MedicationPrescription" and not c.subject_key:
        raise ValueError("MedicationPrescription has no linked medicine recorded.")


@pytest.fixture
def ctx(monkeypatch):
    monkeypatch.setattr(backfill, "write_graph_for", fake_write)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(name="Manager", email="m@test.com", password_hash="x", role="manager")
    db.add(user)
    db.commit()
    res = Resident(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1), created_by=user.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="t.txt", file_type="txt",
                   storage_path="uploads/t.txt", extracted_text=TEXT, uploaded_by=user.id)
    db.add(doc)
    db.commit()
    run_extraction(db, doc, lambda p: json.dumps(REPLY), "test",
                   load_ontology("1.0.0"), requested_by=user.id)
    return db, user


def _row(db, entity_type):
    return db.query(FactCandidate).filter_by(entity_type=entity_type).one()


def test_T15_1_approved_fact_becomes_written(ctx):
    db, user = ctx
    row = _row(db, "Allergy")
    row.status = "approved"
    db.commit()

    summary = backfill.backfill_graph(db, user.id)

    db.refresh(row)
    assert row.status == "written"
    assert summary["newly_written"] == 1
    assert summary["failed"] == []


def test_T15_2_failure_is_reported_and_fact_stays_approved(ctx):
    db, user = ctx
    dose = _row(db, "MedicationPrescription")
    dose.status = "approved"
    dose.subject_key = None
    db.commit()

    summary = backfill.backfill_graph(db, user.id)

    db.refresh(dose)
    assert dose.status == "approved"
    assert len(summary["failed"]) == 1
    assert "no linked medicine" in summary["failed"][0]["reason"]


def test_T15_3_running_twice_is_safe_and_refreshes_written(ctx):
    db, user = ctx
    row = _row(db, "Allergy")
    row.status = "written"
    db.commit()

    summary = backfill.backfill_graph(db, user.id)

    assert summary["newly_written"] == 0
    assert summary["refreshed"] == 1


def test_T15_4_only_manager_can_rebuild():
    assert can("manager", "rebuild_graph")
    assert not can("nurse", "rebuild_graph")
    assert not can("caregiver", "rebuild_graph")