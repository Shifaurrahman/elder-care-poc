import json
import shutil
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
from app.ontology import amendments as svc
from app.ontology.amendments import AmendmentError
from app.ontology.models import AmendmentEvidence, OntologyAmendment
from app.ontology.registry import ONTOLOGY_DIR, load_ontology, ontology_file
from app.residents.models import Resident
from app.ontology.models import OntologyVersion

TEXT = ("Reading books. listening to classical music. knitting. "
        "Previous occupation Bank officer. hearing aid.")

REPLY = {"facts": [
    {"entity_type": "Other", "values": {"text": "Reading books"}, "suggested_type": "Hobby",
     "excerpt": "Reading books", "page": 1, "confidence": 0.9},
    {"entity_type": "Other", "values": {"text": "Listening to classical music"},
     "suggested_type": "Hobby", "excerpt": "listening to classical music", "page": 1,
     "confidence": 0.9},
    {"entity_type": "Other", "values": {"text": "Knitting"}, "suggested_type": "Hobby",
     "excerpt": "knitting", "page": 1, "confidence": 0.9},
    {"entity_type": "Other", "values": {"text": "Bank officer"},
     "suggested_type": "Occupation", "excerpt": "Previous occupation Bank officer",
     "page": 1, "confidence": 0.95},
    {"entity_type": "SensorySupportNeed", "values": {"sensoryType": "hearing"},
     "excerpt": "hearing aid", "page": 1, "confidence": 0.8},
]}


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("ONTOLOGY_VERSION", "1.0.0")
    shutil.copy(ontology_file("1.0.0", ONTOLOGY_DIR), ontology_file("1.0.0", tmp_path))

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    manager = User(name="Manager", email="m@test.com", password_hash="x", role="manager")
    nurse = User(name="Nurse", email="n@test.com", password_hash="x", role="nurse")
    db.add_all([manager, nurse])
    db.commit()
    res = Resident(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1),
                   created_by=manager.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="profile.txt", file_type="txt",
                   storage_path="uploads/profile.txt", extracted_text=TEXT,
                   uploaded_by=nurse.id)
    db.add(doc)
    db.commit()

    db.add(OntologyVersion(version="1.0.0", file_name=ontology_file("1.0.0", tmp_path).name,
                           status="active"))
    db.commit()

    run_extraction(db, doc, lambda p: json.dumps(REPLY), "test-model",
                   load_ontology("1.0.0", tmp_path), requested_by=nurse.id)
    return db, manager, nurse, doc, tmp_path


def _get(db, key):
    return db.query(OntologyAmendment).filter_by(suggested_type=key).one()


def _approve_hobby(db, manager, nurse, tmp):
    svc.propose(db, nurse, directory=tmp)
    return svc.approve(db, _get(db, "Hobby"), manager, directory=tmp)


def test_T9_1_hobby_items_grouped_into_one_proposal(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    hobby = _get(db, "Hobby")
    assert db.query(AmendmentEvidence).filter_by(amendment_id=hobby.id).count() == 3


def test_T9_2_proposing_again_does_not_duplicate(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    svc.propose(db, nurse, directory=tmp)
    assert db.query(OntologyAmendment).count() == 3  # Hobby, Occupation, SensorySupportNeed
    assert db.query(AmendmentEvidence).count() == 5


def test_T9_3_approve_creates_new_version_file(ctx):
    db, manager, nurse, doc, tmp = ctx
    new = _approve_hobby(db, manager, nurse, tmp)

    assert new == "1.1.0"
    assert ontology_file("1.1.0", tmp).exists()
    onto = load_ontology("1.1.0", tmp)
    assert "Hobby" in onto["entityTypes"]
    assert any(r["name"] == "hasHobby" for r in onto["relationshipTypes"])
    amend = _get(db, "Hobby")
    assert amend.status == "approved"
    assert amend.new_version == "1.1.0"


def test_T9_4_activate_changes_current_version(ctx):
    db, manager, nurse, doc, tmp = ctx
    _approve_hobby(db, manager, nurse, tmp)
    svc.activate(db, "1.1.0", manager, directory=tmp)
    assert svc.current_version(db) == "1.1.0"


def test_T9_5_reject_creates_no_file(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    svc.reject(db, _get(db, "Hobby"), manager)
    assert _get(db, "Hobby").status == "rejected"
    assert not ontology_file("1.1.0", tmp).exists()
    assert svc.current_version(db) == "1.0.0"


def test_T9_6_name_clash_refused_and_no_file(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    with pytest.raises(AmendmentError) as e:
        svc.approve(db, _get(db, "Hobby"), manager,
                    overrides={"entity_name": "Medication"}, directory=tmp)
    assert e.value.status == 422
    assert not ontology_file("1.1.0", tmp).exists()


def test_T9_7_database_active_version_overrides_env(ctx, monkeypatch):
    db, manager, nurse, doc, tmp = ctx
    _approve_hobby(db, manager, nurse, tmp)
    svc.activate(db, "1.1.0", manager, directory=tmp)
    monkeypatch.setenv("ONTOLOGY_VERSION", "1.0.0")
    assert svc.current_version(db) == "1.1.0"


def test_T9_8_evidence_shows_excerpts_and_document(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    evidence = svc.evidence(db, _get(db, "Hobby").id)
    assert {e["excerpt"] for e in evidence} == {
        "Reading books", "listening to classical music", "knitting"}
    assert all(e["filename"] == "profile.txt" for e in evidence)


def test_T9_9_reprocess_creates_candidates_under_new_version(ctx):
    db, manager, nurse, doc, tmp = ctx
    _approve_hobby(db, manager, nurse, tmp)
    svc.activate(db, "1.1.0", manager, directory=tmp)

    reply = {"facts": [{"entity_type": "Hobby", "values": {"text": "Gardening"},
                        "excerpt": "Gardening", "page": 1, "confidence": 0.9}]}
    runs = svc.reprocess(db, [doc.id], manager, lambda p: json.dumps(reply), "test-model",
                         directory=tmp)

    assert runs[0]["status"] == "completed"
    new = (db.query(FactCandidate)
           .filter_by(document_id=doc.id, entity_type="Hobby", ontology_version="1.1.0")
           .all())
    assert len(new) == 1
    # "Gardening" is not in the document text, so the quote rule marks it needs_review
    assert new[0].status == "needs_review"


def test_T9_10_reprocess_without_documents_refused(ctx):
    db, manager, nurse, doc, tmp = ctx
    with pytest.raises(AmendmentError) as e:
        svc.reprocess(db, [], manager, lambda p: "{}", "test-model", directory=tmp)
    assert e.value.status == 422


def test_T9_11_occupation_cannot_be_approved(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    with pytest.raises(AmendmentError) as e:
        svc.approve(db, _get(db, "Occupation"), manager, directory=tmp)
    assert e.value.status == 422


def test_T9_12_second_approval_blocked_until_activated(ctx):
    db, manager, nurse, doc, tmp = ctx
    _approve_hobby(db, manager, nurse, tmp)
    with pytest.raises(AmendmentError) as e:
        svc.approve(db, _get(db, "SensorySupportNeed"), manager, directory=tmp)
    assert e.value.status == 409


def test_T9_13_only_manager_can_approve_activate_and_reprocess():
    assert can("manager", "approve_amendment") and not can("nurse", "approve_amendment")
    assert can("manager", "activate_ontology") and not can("nurse", "activate_ontology")
    assert can("manager", "reprocess_documents") and not can("nurse", "reprocess_documents")
    assert can("nurse", "propose_amendment")


def test_T9_27_next_approval_after_activation_creates_1_2_0(ctx):
    db, manager, nurse, doc, tmp = ctx
    _approve_hobby(db, manager, nurse, tmp)          # creates 1.1.0
    svc.activate(db, "1.1.0", manager, directory=tmp)
    svc.propose(db, nurse, directory=tmp)
    new = svc.approve(db, _get(db, "SensorySupportNeed"), manager, directory=tmp)
    assert new == "1.2.0"


def test_T9_28_previous_version_becomes_superseded(ctx):
    db, manager, nurse, doc, tmp = ctx
    _approve_hobby(db, manager, nurse, tmp)              # creates 1.1.0
    svc.activate(db, "1.1.0", manager, directory=tmp)    # 1.1.0 active
    svc.propose(db, nurse, directory=tmp)
    svc.approve(db, _get(db, "SensorySupportNeed"), manager, directory=tmp)  # 1.2.0
    svc.activate(db, "1.2.0", manager, directory=tmp)    # 1.2.0 active

    statuses = {v.version: v.status for v in db.query(OntologyVersion).all()}
    assert statuses["1.2.0"] == "active"
    assert statuses["1.1.0"] == "superseded"
    assert statuses["1.0.0"] == "superseded"