import json
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import run_extraction
from app.ontology.registry import load_ontology
from app.residents.models import Resident

SOURCE = "Lakshmi is allergic to penicillin, causing a rash."


@pytest.fixture
def ctx():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(name="Nurse", email="n@test.com", password_hash="x", role="nurse")
    db.add(user)
    db.commit()
    res = Resident(full_name="Lakshmi Devi", date_of_birth=date(1946, 1, 1), created_by=user.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="t.txt", file_type="txt",
                   storage_path="uploads/t.txt", uploaded_by=user.id, extracted_text=SOURCE)
    db.add(doc)
    db.commit()
    return db, doc, load_ontology("1.0.0")


def _run(ctx, items):
    db, doc, onto = ctx
    run_extraction(db, doc, lambda p: json.dumps({"facts": items}), "test", onto)
    return db.query(FactCandidate).filter_by(document_id=doc.id).all()


ALLERGY = {"substance": "Penicillin"}


def test_T6_11_missing_excerpt_is_rejected(ctx):
    rows = _run(ctx, [{"entity_type": "Allergy", "values": ALLERGY, "confidence": 0.9}])
    assert rows[0].status == "rejected"
    assert "excerpt" in rows[0].reason


def test_T6_12_missing_confidence_is_rejected(ctx):
    rows = _run(ctx, [{"entity_type": "Allergy", "values": ALLERGY,
                       "excerpt": "allergic to penicillin"}])
    assert rows[0].status == "rejected"
    assert "confidence" in rows[0].reason


def test_T6_13_quote_not_in_document_is_needs_review(ctx):
    rows = _run(ctx, [{"entity_type": "Allergy", "values": ALLERGY,
                       "excerpt": "allergic to sulfa", "confidence": 0.9}])
    assert rows[0].status == "needs_review"
    assert rows[0].excerpt_verified is False


def test_T6_14_same_values_with_different_excerpt_are_kept(ctx):
    rows = _run(ctx, [
        {"entity_type": "Allergy", "values": ALLERGY,
         "excerpt": "allergic to penicillin", "confidence": 0.9},
        {"entity_type": "Allergy", "values": ALLERGY,
         "excerpt": "allergic to penicillin, causing a rash", "confidence": 0.9},
    ])
    assert len(rows) == 2