# app/careplan/generate_routes.py
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth.deps import get_db, require_permission
from app.careplan import store
from app.careplan.generate import generate_draft
from app.careplan.graph_queries import GraphUnavailable
from app.careplan.service import SkillError, approved_categories
from app.extraction.claude_extractor import call_claude, model_name
from app.extraction.parsing import ExtractionParseError
from app.residents.models import Resident

router = APIRouter(prefix="/careplan", tags=["care plan"])


class GenerateIn(BaseModel):
    resident_id: int
    category: str   # any approved category file; checked against the approved list


class EditIn(BaseModel):
    text: str


def _plan_error(e: store.PlanError):
    raise HTTPException(status_code=e.status, detail=e.detail)


@router.get("/categories")
def list_categories(user=Depends(require_permission("view_care_plan")), db=Depends(get_db)):
    """Approved care categories. The Care plan tab builds its buttons from this list."""
    return approved_categories(db)


@router.post("/generate", status_code=201)
def generate(
    body: GenerateIn,
    user=Depends(require_permission("generate_care_plan")),
    db=Depends(get_db),
):
    """Generate a draft from approved facts and save it. Nothing is approved here."""
    if db.get(Resident, body.resident_id) is None:
        raise HTTPException(status_code=404, detail="Resident not found")

    try:
        draft = generate_draft(
            db,
            body.resident_id,
            body.category,
            call_model=call_claude,
            model=model_name(),
        )
    except GraphUnavailable as e:
        raise HTTPException(
            status_code=503,
            detail=f"{e}. Plan not generated. Check that Neo4j is running.",
        )
    except SkillError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    except ExtractionParseError as e:
        raise HTTPException(status_code=503, detail=f"Plan generation failed: {e}")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Plan generation failed: {e}")

    plan = store.save_draft(db, draft, user.id)
    return store.get_plan(db, plan.id)


@router.get("/residents/{resident_id}/plans")
def list_resident_plans(
    resident_id: int,
    user=Depends(require_permission("view_care_plan")),
    db=Depends(get_db),
):
    if db.get(Resident, resident_id) is None:
        raise HTTPException(status_code=404, detail="Resident not found")
    return store.list_plans(db, resident_id)


@router.get("/plans/{plan_id}")
def get_plan(
    plan_id: int,
    user=Depends(require_permission("view_care_plan")),
    db=Depends(get_db),
):
    try:
        return store.get_plan(db, plan_id)
    except store.PlanError as e:
        _plan_error(e)


@router.patch("/plans/{plan_id}/items/{item_id}")
def edit_item(
    plan_id: int,
    item_id: int,
    body: EditIn,
    user=Depends(require_permission("review_care_plan")),
    db=Depends(get_db),
):
    try:
        return store.edit_item(db, plan_id, item_id, body.text)
    except store.PlanError as e:
        _plan_error(e)


@router.post("/plans/{plan_id}/items/{item_id}/reject")
def reject_item(
    plan_id: int,
    item_id: int,
    user=Depends(require_permission("review_care_plan")),
    db=Depends(get_db),
):
    try:
        return store.reject_item(db, plan_id, item_id)
    except store.PlanError as e:
        _plan_error(e)


@router.post("/plans/{plan_id}/approve")
def approve(
    plan_id: int,
    user=Depends(require_permission("approve_care_plan")),
    db=Depends(get_db),
):
    try:
        return store.approve_plan(db, plan_id, user)
    except store.PlanError as e:
        _plan_error(e)