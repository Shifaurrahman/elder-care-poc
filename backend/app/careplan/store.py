# app/careplan/store.py
"""Save a generated draft, edit or reject items, and approve. Approved plans are never changed."""
import json
from datetime import datetime

from app.careplan.models import CarePlan, CarePlanItem, CarePlanItemSource


class PlanError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def save_draft(db, draft: dict, user_id: int) -> CarePlan:
    last = (db.query(CarePlan)
            .filter_by(resident_id=draft["resident_id"], category=draft["category"])
            .order_by(CarePlan.version_no.desc()).first())
    plan = CarePlan(
        resident_id=draft["resident_id"],
        category=draft["category"],
        status="draft",
        version_no=(last.version_no + 1) if last else 1,
        skill_version_id=draft["skill_version_id"],
        skill_version_label=draft["skill_version_label"],
        skill_content_hash=draft["skill_content_hash"],
        model=draft.get("model"),
        generated_by=user_id,
        warnings=json.dumps(draft.get("warnings", []), ensure_ascii=False),
        conflicts=json.dumps(draft.get("conflicts", []), ensure_ascii=False),
        information_not_in_records=json.dumps(
            draft.get("information_not_in_records", []), ensure_ascii=False),
    )
    db.add(plan)
    db.flush()

    evidence = {e["fact_id"]: e for e in draft.get("evidence", [])}
    position = 0
    for sec in draft["sections"]:
        if not sec["items"]:
            db.add(CarePlanItem(plan_id=plan.id, section_title=sec["title"], position=position,
                                text=sec.get("empty_text", "No information recorded for this section."),
                                needs_review=False, status="active"))
            position += 1
            continue
        for it in sec["items"]:
            item = CarePlanItem(
                plan_id=plan.id, section_title=sec["title"], position=position,
                text=it["text"], is_suggestion=it["is_suggestion"],
                needs_review=it["needs_review"], review_note=it.get("review_note"),
                source_line=it.get("source_line"), status="active",
            )
            db.add(item)
            db.flush()
            for fid in it["fact_ids"]:
                ev = evidence.get(fid, {})
                db.add(CarePlanItemSource(
                    item_id=item.id, fact_id=fid,
                    document_id=ev.get("document_id"),
                    document_name=ev.get("document_name"),
                    document_date=ev.get("document_date"),
                    excerpt=ev.get("excerpt"),
                    fact_status=ev.get("status"),
                    is_historical=bool(ev.get("is_historical")),
                ))
            position += 1

    db.commit()
    return plan


def get_plan(db, plan_id: int) -> dict:
    plan = db.get(CarePlan, plan_id)
    if plan is None:
        raise PlanError(404, "Care plan not found")
    items = (db.query(CarePlanItem).filter_by(plan_id=plan.id)
             .order_by(CarePlanItem.position).all())
    out_items = []
    for it in items:
        sources = db.query(CarePlanItemSource).filter_by(item_id=it.id).all()
        out_items.append({
            "id": it.id,
            "section": it.section_title,
            "text": it.text,
            "is_suggestion": it.is_suggestion,
            "needs_review": it.needs_review,
            "review_note": it.review_note,
            "source_line": it.source_line,
            "status": it.status,
            "edited": it.edited,
            "original_text": it.original_text,
            "sources": [
                {"fact_id": s.fact_id, "document_id": s.document_id,
                 "document_name": s.document_name, "document_date": s.document_date,
                 "excerpt": s.excerpt, "fact_status": s.fact_status,
                 "is_historical": s.is_historical}
                for s in sources
            ],
        })
    return {
        "id": plan.id,
        "resident_id": plan.resident_id,
        "category": plan.category,
        "status": plan.status,
        "version_no": plan.version_no,
        "skill_version_id": plan.skill_version_id,
        "skill_version_label": plan.skill_version_label,
        "model": plan.model,
        "generated_by": plan.generated_by,
        "generated_at": plan.generated_at,
        "approved_by": plan.approved_by,
        "approved_at": plan.approved_at,
        "warnings": json.loads(plan.warnings or "[]"),
        "conflicts": json.loads(plan.conflicts or "[]"),
        "information_not_in_records": json.loads(plan.information_not_in_records or "[]"),
        "items": out_items,
    }


def _open_draft(db, plan_id: int) -> CarePlan:
    plan = db.get(CarePlan, plan_id)
    if plan is None:
        raise PlanError(404, "Care plan not found")
    if plan.status != "draft":
        raise PlanError(409, f"Plan is {plan.status}. Generate a new draft to make changes.")
    return plan


def edit_item(db, plan_id: int, item_id: int, new_text: str) -> dict:
    _open_draft(db, plan_id)
    item = db.get(CarePlanItem, item_id)
    if item is None or item.plan_id != plan_id:
        raise PlanError(404, "Item not found in this plan")
    text = (new_text or "").strip()
    if not text:
        raise PlanError(422, "Item text cannot be empty")
    if item.status != "active":
        raise PlanError(409, "A rejected item cannot be edited")
    if item.original_text is None:
        item.original_text = item.text
    item.text = text
    item.edited = True
    item.needs_review = False   # the nurse has confirmed the text
    db.commit()
    return {"id": item.id, "text": item.text, "edited": True}


def reject_item(db, plan_id: int, item_id: int) -> dict:
    _open_draft(db, plan_id)
    item = db.get(CarePlanItem, item_id)
    if item is None or item.plan_id != plan_id:
        raise PlanError(404, "Item not found in this plan")
    item.status = "rejected"
    db.commit()
    return {"id": item.id, "status": item.status}


def approve_plan(db, plan_id: int, user) -> dict:
    plan = db.get(CarePlan, plan_id)
    if plan is None:
        raise PlanError(404, "Care plan not found")
    if plan.status == "approved":
        raise PlanError(409, "This plan is already approved")
    if plan.status != "draft":
        raise PlanError(409, f"Plan is {plan.status} and cannot be approved")

    open_flags = (db.query(CarePlanItem)
                  .filter_by(plan_id=plan.id, status="active", needs_review=True).count())
    if open_flags:
        raise PlanError(422, f"{open_flags} item(s) still need review. Edit, reject or confirm them first.")

    # Previous approved plan for this resident and category is kept, marked superseded
    for old in (db.query(CarePlan)
                .filter_by(resident_id=plan.resident_id, category=plan.category, status="approved")
                .all()):
        old.status = "superseded"

    plan.status = "approved"
    plan.approved_by = user.id
    plan.approved_at = datetime.utcnow()
    db.commit()
    return {"id": plan.id, "status": plan.status, "approved_by": user.id}


def list_plans(db, resident_id: int) -> list[dict]:
    rows = (db.query(CarePlan).filter_by(resident_id=resident_id)
            .order_by(CarePlan.category, CarePlan.version_no.desc()).all())
    return [
        {"id": r.id, "category": r.category, "status": r.status,
         "version_no": r.version_no, "generated_at": r.generated_at,
         "approved_at": r.approved_at}
        for r in rows
    ]