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
from app.ontology import amendments as svc
from app.ontology.models import OntologyAmendment
from app.ontology.registry import ONTOLOGY_DIR, load_ontology, ontology_file
from app.residents.models import Resident
from app.review.models import ReviewLog
from app.review.service import accept_amendment

TEXT = ("Reading books. listening to classical music. knitting. Gardening. "
        "Previous occupation Bank officer.")


def _other(text, suggested, excerpt, values=None):
    return {"entity_type": "Other", "values": values or {"text": text},
            "suggested_type": suggested, "excerpt": excerpt, "page": 1, "confidence": 0.9}


REPLY = {"facts": [
    _other("Reading books", "Hobby", "Reading books"),
    _other("Listening to classical music", "Hobby", "listening to classical music"),
    _other("Knitting", "Hobby", "knitting"),
    # Gardening has a field the Hobby type does not allow, so it must stay waiting
    _other("Gardening", "Hobby", "Gardening", values={"text": "Gardening", "nickname": "green"}),
    _other("Bank officer", "Occupation", "Previous occupation Bank officer"),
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
    res = Resident(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1), created_by=manager.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="profile.txt", file_type="txt",
                   storage_path="uploads/profile.txt", extracted_text=TEXT, uploaded_by=nurse.id)
    db.add(doc)
    db.commit()

    run_extraction(db, doc, lambda p: json.dumps(REPLY), "test-model",
                   load_ontology("1.0.0", tmp_path), requested_by=nurse.id)
    return db, manager, nurse, doc, tmp_path


def _hobbies(db, doc):
    return (db.query(FactCandidate)
            .filter_by(document_id=doc.id, suggested_type="Hobby")
            .order_by(FactCandidate.id).all())


def _occupation(db, doc):
    return db.query(FactCandidate).filter_by(document_id=doc.id, suggested_type="Occupation").one()


def _propose_approve_activate(db, manager, nurse, tmp):
    svc.propose(db, nurse, directory=tmp)
    prop = db.query(OntologyAmendment).filter_by(suggested_type="Hobby").one()
    svc.approve(db, prop, manager, directory=tmp)
    return svc.activate(db, "1.1.0", manager, directory=tmp)


def test_T10_1_accepted_hobby_facts_move_to_hobby_on_activation(ctx):
    db, manager, nurse, doc, tmp = ctx
    accept_amendment(db, _hobbies(db, doc)[0].id, nurse)  # one fact accepted by the nurse
    moved = _propose_approve_activate(db, manager, nurse, tmp)

    assert moved == 3  # Reading books, Listening, Knitting (Gardening stays waiting)
    moved_rows = [r for r in _hobbies(db, doc) if r.entity_type == "Hobby"]
    assert len(moved_rows) == 3
    assert all(r.status == "unverified" for r in moved_rows)
    assert all(r.relationship == "hasHobby" for r in moved_rows)


def test_T10_2_invalid_fact_stays_waiting(ctx):
    db, manager, nurse, doc, tmp = ctx
    _propose_approve_activate(db, manager, nurse, tmp)
    gardening = _hobbies(db, doc)[3]
    assert gardening.entity_type == "Other"
    assert gardening.status == "needs_amendment"


def test_T10_3_other_types_stay_waiting(ctx):
    db, manager, nurse, doc, tmp = ctx
    _propose_approve_activate(db, manager, nurse, tmp)
    occupation = _occupation(db, doc)
    assert occupation.entity_type == "Other"
    assert occupation.status == "needs_amendment"


def test_T10_4_approved_and_rejected_facts_are_untouched(ctx):
    db, manager, nurse, doc, tmp = ctx
    hobbies = _hobbies(db, doc)
    hobbies[1].status = "approved"
    hobbies[2].status = "rejected"
    db.commit()

    moved = _propose_approve_activate(db, manager, nurse, tmp)

    assert moved == 1  # only Reading books was waiting and valid
    assert hobbies[1].status == "approved" and hobbies[1].entity_type == "Other"
    assert hobbies[2].status == "rejected" and hobbies[2].entity_type == "Other"
    assert hobbies[0].entity_type == "Hobby" and hobbies[0].status == "unverified"


def test_T10_5_second_activation_moves_nothing_and_logs_each_move(ctx):
    db, manager, nurse, doc, tmp = ctx
    first = _propose_approve_activate(db, manager, nurse, tmp)
    second = svc.activate(db, "1.1.0", manager, directory=tmp)

    assert first == 3
    assert second == 0
    logs = db.query(ReviewLog).filter_by(action="ontology_update").count()
    assert logs == 3