import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc

from app.auth.deps import get_db, require_permission
from app.documents.models import Document
from app.ontology.amendments import current_version
from app.ontology.registry import load_ontology
from .claude_extractor import call_claude, model_name
from .models import ExtractionRun, FactCandidate
from .pipeline import run_extraction

router = APIRouter(prefix="/documents", tags=["extraction"])


def _get_document(db, document_id: int) -> Document:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def _run_out(run: ExtractionRun) -> dict:
    return {
        "run_id": run.id,
        "status": run.status,
        "error": run.error,
        "model": run.model,
        "ontology_version": run.ontology_version,
        "candidates_found": run.candidates_found,
        "skipped_duplicates": run.skipped_duplicates,
    }


def _candidate_out(c: FactCandidate) -> dict:
    return {
        "id": c.id,
        "entity_type": c.entity_type,
        "suggested_type": c.suggested_type,
        "relationship": c.relationship,
        "values": json.loads(c.values_json),
        "excerpt": c.excerpt,
        "excerpt_verified": c.excerpt_verified,
        "page": c.page,
        "confidence": c.confidence,
        "status": c.status,
        "reason": c.reason,
        "ontology_version": c.ontology_version,
    }


@router.post("/{document_id}/extract")
def extract_facts(
    document_id: int,
    user=Depends(require_permission("extract_facts")),
    db=Depends(get_db),
):
    doc = _get_document(db, document_id)
    onto = load_ontology(current_version(db))
    run = run_extraction(db, doc, call_claude, model_name(), onto, requested_by=user.id)
    return _run_out(run)


@router.get("/{document_id}/extraction-runs")
def list_runs(
    document_id: int,
    user=Depends(require_permission("view_residents")),
    db=Depends(get_db),
):
    _get_document(db, document_id)
    runs = (
        db.query(ExtractionRun)
        .filter(ExtractionRun.document_id == document_id)
        .order_by(desc(ExtractionRun.id))
        .all()
    )
    return [_run_out(r) for r in runs]


@router.get("/{document_id}/candidates")
def list_candidates(
    document_id: int,
    user=Depends(require_permission("view_residents")),
    db=Depends(get_db),
):
    _get_document(db, document_id)
    rows = (
        db.query(FactCandidate)
        .filter(FactCandidate.document_id == document_id)
        .order_by(FactCandidate.id)
        .all()
    )
    return [_candidate_out(c) for c in rows]