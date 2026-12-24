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
from app.ontology.amendments import AmendmentError
from app.ontology.models import OntologyAmendment
from app.ontology.registry import ONTOLOGY_DIR, load_ontology, ontology_file, resolve_attributes
from app.residents.models import Resident
from app.review.service import accept_amendment

TEXT = "Allergy Penicillin causing a rash. Nickname pen."

REPLY = {"facts": [
    {"entity_type": "Allergy", "values": {"substance": "Penicillin", "nickname": "pen"},
     "excerpt": "Allergy Penicillin", "page": 1, "confidence": 0.9},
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


def _proposal(db, key):
    return db.query(OntologyAmendment).filter_by(suggested_type=key).one()


def test_T9_22_unknown_field_becomes_field_proposal(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    change = json.loads(_proposal(db, "Allergy.nickname").change_json)
    assert change["kind"] == "add_field"
    assert change["target"] == "Allergy"
    assert change["field"] == "nickname"


def test_T9_23_approve_field_creates_version_with_new_field(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    new = svc.approve(db, _proposal(db, "Allergy.nickname"), manager, directory=tmp)

    assert new == "1.1.0"
    onto = load_ontology("1.1.0", tmp)
    assert "nickname" in resolve_attributes(onto, "Allergy")


def test_T9_24_existing_field_cannot_be_added_again(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    with pytest.raises(AmendmentError) as e:
        svc.approve(db, _proposal(db, "Allergy.nickname"), manager,
                    overrides={"field_name": "substance"}, directory=tmp)
    assert e.value.status == 422
    assert "already has a field" in e.value.detail


def test_T9_25_unknown_field_type_refused(ctx):
    db, manager, nurse, doc, tmp = ctx
    svc.propose(db, nurse, directory=tmp)
    with pytest.raises(AmendmentError) as e:
        svc.approve(db, _proposal(db, "Allergy.nickname"), manager,
                    overrides={"field_type": "Banana"}, directory=tmp)
    assert e.value.status == 422
    assert not ontology_file("1.1.0", tmp).exists()


def test_T9_26_accepting_a_fact_creates_its_proposal(ctx):
    db, manager, nurse, doc, tmp = ctx
    row = db.query(FactCandidate).filter_by(document_id=doc.id).one()
    accept_amendment(db, row.id, nurse)
    assert _proposal(db, "Allergy.nickname").status == "pending"