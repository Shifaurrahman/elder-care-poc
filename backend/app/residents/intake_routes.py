from fastapi import APIRouter, Depends, HTTPException

from app.auth.deps import get_db, require_permission
from app.auth.permissions import can
from app.extraction.claude_extractor import call_claude, model_name
from app.ontology.amendments import current_version
from app.ontology.registry import load_ontology
from app.residents.intake import (
    IntakeError, IntakeIn, create_resident_with_intake,
    intake_summary, retry_intake_extraction,
)

router = APIRouter(prefix="/residents", tags=["intake"])


def _fail(e: IntakeError):
    raise HTTPException(status_code=e.status, detail=e.detail)


@router.post("/intake", status_code=201)
def create_intake(data: IntakeIn, user=Depends(require_permission("create_resident")),
                  db=Depends(get_db)):
    """Save a resident. If medical notes are given, extract candidate facts from them."""
    if data.medical_notes and not can(user.role, "extract_facts"):
        raise HTTPException(status_code=403, detail="You cannot extract facts from notes")
    onto = load_ontology(current_version(db))
    return create_resident_with_intake(db, user, data, call_claude, model_name(), onto)


@router.post("/{resident_id}/intake/extract")
def retry_intake(resident_id: int, user=Depends(require_permission("extract_facts")),
                 db=Depends(get_db)):
    """Retry extraction from the saved notes. Creates no resident and no duplicate candidates."""
    onto = load_ontology(current_version(db))
    try:
        return retry_intake_extraction(db, resident_id, user, call_claude, model_name(), onto)
    except IntakeError as e:
        _fail(e)


@router.get("/{resident_id}/intake")
def get_intake(resident_id: int, user=Depends(require_permission("view_residents")),
               db=Depends(get_db)):
    try:
        return intake_summary(db, resident_id)
    except IntakeError as e:
        _fail(e)