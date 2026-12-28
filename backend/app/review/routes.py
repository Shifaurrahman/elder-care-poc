import json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth.deps import get_db, require_permission
from app.ontology.amendments import current_version
from app.ontology.registry import load_ontology
from . import service as svc
from .service import ReviewError

router = APIRouter(prefix="/candidates", tags=["review"])


class EditIn(BaseModel):
    values: dict


class ReclassifyIn(BaseModel):
    entity_type: str
    values: dict


def _fail(e: ReviewError):
    raise HTTPException(status_code=e.status, detail=e.detail)


@router.post("/{candidate_id}/approve")
def approve(candidate_id: int, user=Depends(require_permission("review_facts")), db=Depends(get_db)):
    try:
        return svc.approve_candidate(db, candidate_id, user)
    except ReviewError as e:
        _fail(e)


@router.post("/{candidate_id}/reject")
def reject(candidate_id: int, user=Depends(require_permission("review_facts")), db=Depends(get_db)):
    try:
        return svc.reject_candidate(db, candidate_id, user)
    except ReviewError as e:
        _fail(e)


@router.post("/{candidate_id}/accept-amendment")
def accept_amendment(candidate_id: int, user=Depends(require_permission("review_facts")),
                     db=Depends(get_db)):
    try:
        return svc.accept_amendment(db, candidate_id, user)
    except ReviewError as e:
        _fail(e)


@router.post("/{candidate_id}/reclassify")
def reclassify(candidate_id: int, data: ReclassifyIn,
               user=Depends(require_permission("review_facts")), db=Depends(get_db)):
    try:
        return svc.reclassify(db, candidate_id, data.entity_type, data.values, user,
                              load_ontology(current_version(db)))
    except ReviewError as e:
        _fail(e)


@router.patch("/{candidate_id}")
def edit(candidate_id: int, data: EditIn, user=Depends(require_permission("review_facts")),
         db=Depends(get_db)):
    try:
        c = svc.edit_candidate(db, candidate_id, data.values, user,
                               load_ontology(current_version(db)))
    except ReviewError as e:
        _fail(e)
    return {"id": c.id, "status": c.status, "values": json.loads(c.values_json)}


@router.post("/{candidate_id}/write-graph")
def write_graph(candidate_id: int, user=Depends(require_permission("review_facts")),
                db=Depends(get_db)):
    try:
        return svc.retry_graph_write(db, candidate_id, user)
    except ReviewError as e:
        _fail(e)