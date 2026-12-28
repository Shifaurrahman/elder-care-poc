import pytest

from app.ontology.registry import load_ontology, value_vocabulary


def test_T13_1_vocabulary_read_from_file():
    onto = load_ontology("1.0.0")
    terms = value_vocabulary(onto)
    assert "string" in terms and "Quantity" in terms and "CodeableConcept" in terms


def test_T13_2_vocabulary_matches_1_2_0():
    assert value_vocabulary(load_ontology("1.2.0")) == value_vocabulary(load_ontology("1.0.0"))


def test_T13_3_unknown_type_refused_by_vocabulary(tmp_path, monkeypatch):
    import json, shutil
    from datetime import date
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.auth.models import Base, User
    from app.ontology import amendments as svc
    from app.ontology.amendments import AmendmentError
    from app.ontology.models import OntologyAmendment
    from app.ontology.registry import ONTOLOGY_DIR, ontology_file
    from app.documents.models import Document
    from app.extraction.pipeline import run_extraction
    from app.residents.models import Resident

    monkeypatch.setenv("ONTOLOGY_VERSION", "1.0.0")
    shutil.copy(ontology_file("1.0.0", ONTOLOGY_DIR), ontology_file("1.0.0", tmp_path))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    manager = User(name="M", email="m@t.com", password_hash="x", role="manager")
    nurse = User(name="N", email="n@t.com", password_hash="x", role="nurse")
    db.add_all([manager, nurse]); db.commit()
    res = Resident(full_name="L", date_of_birth=date(1946, 1, 1), created_by=manager.id)
    db.add(res); db.commit()
    doc = Document(resident_id=res.id, filename="p.txt", file_type="txt",
                   storage_path="uploads/p.txt", extracted_text="Allergy Penicillin rash",
                   uploaded_by=nurse.id)
    db.add(doc); db.commit()
    reply = {"facts": [{"entity_type": "Allergy",
                        "values": {"substance": "Penicillin", "nickname": "pen"},
                        "excerpt": "Allergy Penicillin", "confidence": 0.9}]}
    run_extraction(db, doc, lambda p: json.dumps(reply), "test", load_ontology("1.0.0", tmp_path))
    svc.propose(db, nurse, directory=tmp_path)
    prop = db.query(OntologyAmendment).filter_by(suggested_type="Allergy.nickname").one()
    with pytest.raises(AmendmentError) as e:
        svc.approve(db, prop, manager, overrides={"field_type": "Banana"}, directory=tmp_path)
    assert e.value.status == 422