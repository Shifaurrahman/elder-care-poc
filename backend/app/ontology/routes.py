import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth.deps import get_current_user, get_db, require_permission
from app.extraction.claude_extractor import call_claude, model_name
from app.ontology.registry import OntologyError, load_ontology, relationship_for
from . import amendments as svc
from .amendments import AmendmentError
from .models import AmendmentEvidence, OntologyAmendment, OntologyVersion

router = APIRouter(prefix="/ontology", tags=["ontology"])


class ApproveIn(BaseModel):
    entity_name: Optional[str] = None
    relationship_name: Optional[str] = None
    description: Optional[str] = None
    attributes: Optional[dict[str, str]] = None
    required: Optional[list[str]] = None
    policy_override: bool = False
    field_name: Optional[str] = None
    field_type: Optional[str] = None


class ReprocessIn(BaseModel):
    document_ids: list[int]


def _fail(e: AmendmentError):
    raise HTTPException(status_code=e.status, detail=e.detail)


def _get_amendment(db, amendment_id: int) -> OntologyAmendment:
    amendment = db.get(OntologyAmendment, amendment_id)
    if amendment is None:
        raise HTTPException(status_code=404, detail="Amendment not found")
    return amendment


def _amendment_out(a: OntologyAmendment, db) -> dict:
    evidence_count = db.query(AmendmentEvidence).filter_by(amendment_id=a.id).count()
    return {
        "id": a.id,
        "status": a.status,
        "suggested_type": a.suggested_type,
        "entity_name": a.entity_name,
        "relationship_name": a.relationship_name,
        "reason": a.reason,
        "new_version": a.new_version,
        "evidence_count": evidence_count,
        "change": json.loads(a.change_json),
    }


@router.get("/active")
def get_active(user=Depends(get_current_user), db=Depends(get_db)):
    version = svc.current_version(db)
    try:
        onto = load_ontology(version)
    except OntologyError as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Types a fact can actually be stored as: not abstract, and linked to a resident.
    storable = [
        name for name, spec in onto["entityTypes"].items()
        if not spec.get("abstract") and relationship_for(onto, name) is not None
    ]

    return {
        "version": version,
        "name": onto["ontology"]["name"],
        "status": onto["ontology"].get("status", "unknown"),
        "entityTypes": list(onto["entityTypes"].keys()),
        "storableTypes": storable,
        "typeRules": onto.get("typeRules", []),
        "valueVocabulary": onto.get("valueVocabulary", []),
    }


@router.get("/versions")
def list_versions(user=Depends(get_current_user), db=Depends(get_db)):
    active = svc.current_version(db)
    rows = db.query(OntologyVersion).order_by(OntologyVersion.id).all()
    return [
        {"version": r.version, "status": r.status, "file_name": r.file_name,
         "active": r.version == active}
        for r in rows
    ]


@router.get("/amendments")
def list_amendments(status: Optional[str] = None, user=Depends(get_current_user),
                    db=Depends(get_db)):
    query = db.query(OntologyAmendment)
    if status:
        query = query.filter_by(status=status)
    return [_amendment_out(a, db) for a in query.order_by(OntologyAmendment.id).all()]


@router.post("/amendments/propose")
def propose(user=Depends(require_permission("propose_amendment")), db=Depends(get_db)):
    rows = svc.propose(db, user)
    return [_amendment_out(a, db) for a in rows]


@router.get("/amendments/{amendment_id}/evidence")
def amendment_evidence(amendment_id: int, user=Depends(get_current_user),
                       db=Depends(get_db)):
    _get_amendment(db, amendment_id)
    return svc.evidence(db, amendment_id)


@router.post("/amendments/{amendment_id}/approve")
def approve(amendment_id: int, data: Optional[ApproveIn] = None,
            user=Depends(require_permission("approve_amendment")), db=Depends(get_db)):
    amendment = _get_amendment(db, amendment_id)
    overrides = data.model_dump(exclude_none=True) if data else {}
    try:
        version = svc.approve(db, amendment, user, overrides)
    except AmendmentError as e:
        _fail(e)
    return {"id": amendment.id, "status": amendment.status, "new_version": version}


@router.post("/amendments/{amendment_id}/reject")
def reject(amendment_id: int, user=Depends(require_permission("approve_amendment")),
           db=Depends(get_db)):
    amendment = _get_amendment(db, amendment_id)
    try:
        svc.reject(db, amendment, user)
    except AmendmentError as e:
        _fail(e)
    return {"id": amendment.id, "status": amendment.status}


@router.post("/versions/{version}/activate")
def activate(version: str, user=Depends(require_permission("activate_ontology")),
             db=Depends(get_db)):
    try:
        moved = svc.activate(db, version, user)
    except AmendmentError as e:
        _fail(e)
    return {"active": version, "updated_facts": moved}


@router.post("/reprocess")
def reprocess(data: ReprocessIn, user=Depends(require_permission("reprocess_documents")),
              db=Depends(get_db)):
    try:
        return svc.reprocess(db, data.document_ids, user, call_claude, model_name())
    except AmendmentError as e:
        _fail(e)


@router.post("/apply-waiting")
def apply_waiting(user=Depends(require_permission("activate_ontology")), db=Depends(get_db)):
    version = svc.current_version(db)
    onto = load_ontology(version)
    moved = svc.apply_active_version(db, user.id, onto)
    return {"active": version, "updated_facts": moved}