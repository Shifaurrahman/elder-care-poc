import json
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.careplan import store
from app.careplan.generate import generate_draft
from app.careplan.models import CarePlan, CarePlanItem, CarePlanItemSource
from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import run_extraction
from app.ontology.registry import load_ontology
from app.residents.models import Resident
from app.review.models import ReviewLog  # noqa: registers the table
from helpers_careplan import approve_careplan_skills

REPLY = {"facts": [
    {"entity_type": "MedicationPrescription", "values": {"dose": "5 mg"},
     "subject": "Amlodipine", "excerpt": "Amlodipine 5 mg once daily", "confidence": 0.9},
]}


@pytest.fixture
def ctx():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    nurse = User(name="N", email="n@t.com", password_hash="x", role="nurse")
    manager = User(name="M", email="m@t.com", password_hash="x", role="manager")
    db.add_all([nurse, manager])
    db.commit()
    res = Resident(full_name="Test Elder", date_of_birth=date(1950, 5, 10), created_by=nurse.id)
    db.add(res)
    db.commit()
    doc = Document(resident_id=res.id, filename="profile.pdf", file_type="pdf",
                   storage_path="uploads/p.pdf", extracted_text="Amlodipine 5 mg once daily.",
                   uploaded_by=nurse.id, document_date="2026-12-01")
    db.add(doc)
    db.commit()
    run_extraction(db, doc, lambda p: json.dumps(REPLY), "test",
                   load_ontology("1.0.0"), requested_by=nurse.id)
    for row in db.query(FactCandidate).all():
        row.status = "approved"
    approve_careplan_skills(db)
    return db, res, nurse, manager


def _draft(db, res, reply):
    return generate_draft(db, res.id, "medication", lambda p: json.dumps(reply), "test")


def _reply_with_item(fact_ids, text="Amlodipine 5 mg once daily."):
    return {"sections": [{"title": "Medication plan", "items": [
        {"text": text, "fact_ids": fact_ids}]}]}


def test_T23_1_save_draft_keeps_items_and_sources(ctx):
    db, res, nurse, manager = ctx
    fid = db.query(FactCandidate).one().id
    plan = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    out = store.get_plan(db, plan.id)
    assert out["status"] == "draft"
    assert out["items"][0]["sources"][0]["fact_id"] == fid
    assert out["items"][0]["sources"][0]["document_name"] == "profile.pdf"


def test_T23_2_second_generate_creates_next_version(ctx):
    db, res, nurse, manager = ctx
    fid = db.query(FactCandidate).one().id
    p1 = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    p2 = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    assert p1.version_no == 1 and p2.version_no == 2


def test_T23_3_edit_keeps_original_text(ctx):
    db, res, nurse, manager = ctx
    fid = db.query(FactCandidate).one().id
    plan = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    item = db.query(CarePlanItem).filter_by(plan_id=plan.id).one()
    store.edit_item(db, plan.id, item.id, "Amlodipine 5 mg once daily, with breakfast.")
    db.refresh(item)
    assert item.edited is True
    assert item.original_text == "Amlodipine 5 mg once daily."


def test_T23_4_reject_item_excludes_from_active(ctx):
    db, res, nurse, manager = ctx
    fid = db.query(FactCandidate).one().id
    plan = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    item = db.query(CarePlanItem).filter_by(plan_id=plan.id).one()
    store.reject_item(db, plan.id, item.id)
    db.refresh(item)
    assert item.status == "rejected"


def test_T23_5_approve_blocked_while_item_needs_review(ctx):
    db, res, nurse, manager = ctx
    plan = store.save_draft(db, _draft(db, res, _reply_with_item([])), nurse.id)
    with pytest.raises(store.PlanError) as e:
        store.approve_plan(db, plan.id, manager)
    assert e.value.status == 422


def test_T23_6_approve_records_approver_and_locks_plan(ctx):
    db, res, nurse, manager = ctx
    fid = db.query(FactCandidate).one().id
    plan = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    store.approve_plan(db, plan.id, manager)
    out = store.get_plan(db, plan.id)
    assert out["status"] == "approved"
    assert out["approved_by"] == manager.id
    with pytest.raises(store.PlanError):
        store.edit_item(db, plan.id, out["items"][0]["id"], "change")


def test_T23_7_new_approval_supersedes_old_and_keeps_it(ctx):
    db, res, nurse, manager = ctx
    fid = db.query(FactCandidate).one().id
    p1 = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    store.approve_plan(db, p1.id, manager)
    p2 = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    store.approve_plan(db, p2.id, manager)
    assert db.get(CarePlan, p1.id).status == "superseded"
    assert db.get(CarePlan, p2.id).status == "approved"


def test_T23_8_approved_plan_cannot_be_rejected_or_edited(ctx):
    db, res, nurse, manager = ctx
    fid = db.query(FactCandidate).one().id
    plan = store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    store.approve_plan(db, plan.id, manager)
    item = db.query(CarePlanItem).filter_by(plan_id=plan.id).one()
    with pytest.raises(store.PlanError):
        store.reject_item(db, plan.id, item.id)


def test_T23_9_list_plans_per_resident(ctx):
    db, res, nurse, manager = ctx
    fid = db.query(FactCandidate).one().id
    store.save_draft(db, _draft(db, res, _reply_with_item([fid])), nurse.id)
    rows = store.list_plans(db, res.id)
    assert len(rows) == 1 and rows[0]["status"] == "draft"