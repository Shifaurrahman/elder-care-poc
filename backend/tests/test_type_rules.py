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
from app.ontology.jsonld import read_jsonld, to_jsonld
from app.ontology.models import OntologyAmendment
from app.ontology.registry import ONTOLOGY_DIR, load_ontology, ontology_file, type_rule
from app.residents.models import Resident

TEXT = "Age 68. Previous occupation Bank officer."
REPLY = {"facts": [
    {"entity_type": "Other", "values": {"text": "Age 68"}, "suggested_type": "Age",
     "excerpt": "Age 68", "page": 1, "confidence": 0.9},
    {"entity_type": "Other", "values": {"text": "Bank officer"}, "suggested_type": "Occupation",
     "excerpt": "Previous occupation Bank officer", "page": 1, "confidence": 0.9},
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
    doc = Document(resident_id=res.id, filename="p.txt", file_type="txt",
                   storage_path="uploads/p.txt", extracted_text=TEXT, uploaded_by=nurse.id)
    db.add(doc)
    db.commit()
    run_extraction(db, doc, lambda p: json.dumps(REPLY), "test",
                   load_ontology("1.0.0", tmp_path), requested_by=nurse.id)
    svc.propose(db, nurse, directory=tmp_path)
    return db, manager, nurse, tmp_path


def _prop(db, key):
    return db.query(OntologyAmendment).filter_by(suggested_type=key).one()


def test_T12_1_rules_are_read_from_file():
    onto = load_ontology("1.0.0")
    assert type_rule(onto, "Age")["mode"] == "blocked"
    assert type_rule(onto, "Occupation")["mode"] == "override"
    assert type_rule(onto, "Hobby") is None


def test_T12_2_rules_survive_write_and_read(tmp_path):
    onto = read_jsonld(ontology_file("1.0.0", ONTOLOGY_DIR))
    path = tmp_path / "round.jsonld"
    path.write_text(json.dumps(to_jsonld(onto)), encoding="utf-8")
    from app.ontology.jsonld import read_jsonld as read_again
    again = read_again(path)
    assert [r["term"] for r in again["typeRules"]] == ["Age", "Occupation"]


def test_T12_3_age_blocked_by_rule_even_with_override(ctx):
    db, manager, nurse, tmp = ctx
    with pytest.raises(AmendmentError) as e:
        svc.approve(db, _prop(db, "Age"), manager,
                    overrides={"policy_override": True}, directory=tmp)
    assert e.value.status == 422


def test_T12_4_occupation_needs_override_from_rule(ctx):
    db, manager, nurse, tmp = ctx
    with pytest.raises(AmendmentError) as e:
        svc.approve(db, _prop(db, "Occupation"), manager, directory=tmp)
    assert e.value.status == 422
    assert "override" in e.value.detail.lower()