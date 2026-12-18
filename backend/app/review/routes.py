import json
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth.deps import get_db, require_permission
from app.extraction.models import FactCandidate
from app.ontology.registry import load_active_ontology
from .models import ReviewLog
from .service import edit_candidate, ReviewError

router = APIRouter(prefix="/candidates", tags=["review"])


class EditIn(BaseModel):
    values: dict


def _decide(db, candidate_id: int, action: str, new_status: str, user) -> dict:
    candidate = db.get(FactCandidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    # Only unverified facts can be decided. This stops a second click from changing a decision.
    if candidate.status != "unverified":
        raise HTTPException(
            status_code=409,
            detail=f"Only unverified facts can be reviewed (current status: {candidate.status})",
        )

    old_status = candidate.status
    candidate.status = new_status
    db.add(ReviewLog(
        candidate_id=candidate.id,
        action=action,
        old_status=old_status,
        new_status=new_status,
        decided_by=user.id,
        decided_at=datetime.utcnow(),
    ))
    db.commit()
    return {"id": candidate.id, "status": candidate.status}


@router.post("/{candidate_id}/approve")
def approve_candidate(
    candidate_id: int,
    user=Depends(require_permission("review_facts")),
    db=Depends(get_db),
):
    return _decide(db, candidate_id, "approve", "approved", user)


@router.post("/{candidate_id}/reject")
def reject_candidate(
    candidate_id: int,
    user=Depends(require_permission("review_facts")),
    db=Depends(get_db),
):
    return _decide(db, candidate_id, "reject", "rejected", user)


@router.patch("/{candidate_id}")
def edit_candidate_route(
    candidate_id: int,
    data: EditIn,
    user=Depends(require_permission("review_facts")),
    db=Depends(get_db),
):
    try:
        candidate = edit_candidate(db, candidate_id, data.values, user, load_active_ontology())
    except ReviewError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    return {
        "id": candidate.id,
        "status": candidate.status,
        "values": json.loads(candidate.values_json),
    }