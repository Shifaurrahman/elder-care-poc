import json
from datetime import date

import pytest
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import run_extraction
from app.graph import client
from app.graph.writer import write_fact as _real_write_fact
from app.ontology.registry import load_ontology
from app.residents.models import Resident
from app.review import service as svc
from app.review.service import ReviewError

PREFIX = "Test_"
TEXT = "Allergy Penicillin. Amlodipine 5 mg once daily."
REPLY = {"facts": [
    {"entity_type": "Allergy", "values": {"substance": "Penicillin"},
     "excerpt": "Allergy Penicillin", "page": 1, "confidence": 0.9},
]}


def _clear_test_graph():
    with client.get_driver().session() as s:
        s.run(f"MATCH (n) WHERE any(l IN labels(n) WHERE l STARTS WITH '{PREFIX}') DETACH DELETE n")


@pytest.fixture(scope="module", autouse=True)
def neo():
    client.init_driver()
    _clear_test_graph()
    yield
    _clear_test_graph()
    client.close_driver()


@pytest.fixture
def ctx():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    nurse = User(name="Nurse", email="n@test.com", password_hash="x", role="nurse")
    db.add(nurse)
    db.commit()
    res = Resident(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1), created_by=nurse.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="t.txt", file_type="txt",
                   storage_path="uploads/t.txt", extracted_text=TEXT, uploaded_by=nurse.id)
    db.add(doc)
    db.commit()
    run_extraction(db, doc, lambda p: json.dumps(REPLY), "test", load_ontology("1.0.0"),
                   requested_by=nurse.id)
    row = db.query(FactCandidate).filter_by(document_id=doc.id).one()
    row.status = "unverified"
    db.commit()
    return db, nurse, row


def test_G8_11_neo4j_down_keeps_candidate_approved(ctx, monkeypatch):
    db, nurse, row = ctx

    def boom(*a, **k):
        raise RuntimeError("Neo4j unavailable")

    monkeypatch.setattr("app.graph.writer.write_fact", boom)
    result = svc.approve_candidate(db, row.id, nurse, label_prefix=PREFIX)
    db.refresh(row)
    assert result["graph_status"] == "failed"
    assert "unavailable" in result["graph_error"]
    assert row.status == "approved"


def test_G8_12_retry_after_recovery_writes_and_marks_written(ctx, monkeypatch):
    db, nurse, row = ctx

    def boom(*a, **k):
        raise RuntimeError("Neo4j unavailable")

    monkeypatch.setattr("app.graph.writer.write_fact", boom)
    first = svc.approve_candidate(db, row.id, nurse, label_prefix=PREFIX)
    assert first["graph_status"] == "failed"
    db.refresh(row)
    assert row.status == "approved"

    monkeypatch.setattr("app.graph.writer.write_fact", _real_write_fact)
    result = svc.retry_graph_write(db, row.id, nurse, label_prefix=PREFIX)
    db.refresh(row)
    assert result["graph_status"] == "written"
    assert row.status == "written"


def test_G8_13_written_fact_cannot_be_retried(ctx):
    db, nurse, row = ctx
    row.status = "written"
    db.commit()
    with pytest.raises(ReviewError) as e:
        svc.retry_graph_write(db, row.id, nurse, label_prefix=PREFIX)
    assert e.value.status == 409


def test_G8_14_caregiver_has_no_review_permission():
    from app.auth.permissions import can
    assert not can("caregiver", "review_facts")
    assert can("nurse", "review_facts") and can("manager", "review_facts")


def test_G8_15_subject_is_normalised_for_supersession():
    from app.graph.writer import normalise_subject
    assert normalise_subject("Amlodipine ") == normalise_subject("amlodipine")