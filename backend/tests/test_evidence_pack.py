import json
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.careplan.evidence import build_evidence_pack
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import run_extraction
from app.ontology.registry import load_ontology
from app.residents.models import Resident
from app.review.models import ReviewLog  # noqa: registers the table

TEXT = "Allergy Sulfa drugs. Amlodipine 5 mg once daily. Amlodipine 10 mg twice daily."


@pytest.fixture
def setup():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(name="N", email="n@t.com", password_hash="x", role="nurse")
    db.add(user)
    db.commit()
    res = Resident(full_name="Test Elder", date_of_birth=date(1950, 5, 10), created_by=user.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="profile.txt", file_type="txt",
                   storage_path="uploads/p.txt", extracted_text=TEXT,
                   uploaded_by=user.id, document_date="2026-12-01")
    db.add(doc)
    db.commit()
    return db, user, res, doc


def _extract(db, doc, user, facts):
    run_extraction(db, doc, lambda p: json.dumps({"facts": facts}), "test",
                   load_ontology("1.0.0"), requested_by=user.id)


def test_T19_1_only_confirmed_facts_are_evidence(setup):
    db, user, res, doc = setup
    _extract(db, doc, user, [
        {"entity_type": "Allergy", "values": {"substance": "Sulfa drugs"},
         "excerpt": "Allergy Sulfa drugs", "confidence": 0.9},
        {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg"},
         "subject": "Amlodipine", "excerpt": "Amlodipine 5 mg once daily", "confidence": 0.9},
    ])
    allergy = db.query(FactCandidate).filter_by(entity_type="Allergy").one()
    dose = db.query(FactCandidate).filter_by(entity_type="MedicationPrescription").one()
    allergy.status = "approved"
    dose.status = "rejected"
    db.commit()

    pack = build_evidence_pack(db, res.id)

    assert [i.entity_type for i in pack.items] == ["Allergy"]
    assert pack.excluded == {"rejected": 1}


def test_T19_2_earlier_dose_is_historical(setup):
    db, user, res, doc = setup
    _extract(db, doc, user, [
        {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg"},
         "subject": "Amlodipine", "excerpt": "Amlodipine 5 mg once daily",
         "confidence": 0.9, "effective_date": "2026-12-01"},
        {"entity_type": "MedicationPrescription", "values": {"dose": "10 mg"},
         "subject": "Amlodipine", "excerpt": "Amlodipine 10 mg twice daily",
         "confidence": 0.9, "effective_date": "2026-12-15"},
    ])
    for row in db.query(FactCandidate).all():
        row.status = "approved"
    db.commit()

    pack = build_evidence_pack(db, res.id)
    by_dose = {i.values["dose"]: i for i in pack.items}

    assert by_dose["5 mg"].is_historical is True
    assert by_dose["10 mg"].is_historical is False


def test_T19_3_missing_required_type_is_a_gap(setup):
    db, user, res, doc = setup
    _extract(db, doc, user, [
        {"entity_type": "Allergy", "values": {"substance": "Sulfa drugs"},
         "excerpt": "Allergy Sulfa drugs", "confidence": 0.9},
    ])
    db.query(FactCandidate).one().status = "approved"
    db.commit()

    pack = build_evidence_pack(db, res.id,
                               required_types=["Allergy", "MedicationPrescription"])

    assert any("MedicationPrescription" in g for g in pack.gaps)
    assert not any("Allergy" in g for g in pack.gaps)


def test_T19_4_items_carry_provenance(setup):
    db, user, res, doc = setup
    _extract(db, doc, user, [
        {"entity_type": "Allergy", "values": {"substance": "Sulfa drugs"},
         "excerpt": "Allergy Sulfa drugs", "confidence": 0.9},
    ])
    db.query(FactCandidate).one().status = "approved"
    db.commit()

    item = build_evidence_pack(db, res.id).items[0]

    assert item.document_name == "profile.txt"
    assert item.document_date == "2026-12-01"
    assert item.excerpt == "Allergy Sulfa drugs"
    assert item.excerpt_verified is True
    assert item.ontology_version == "1.0.0"
    assert item.source_kind == "upload"