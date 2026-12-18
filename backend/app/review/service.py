import json
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from app.extraction.models import FactCandidate
from app.extraction.pipeline import content_hash
from app.ontology.registry import validate_entity
from .models import ReviewLog


class ReviewError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def edit_candidate(db, candidate_id: int, new_values: dict, user, ontology: dict) -> FactCandidate:
    # Read the user id first, so no lazy load (and no autoflush) happens mid-update
    user_id = user.id

    candidate = db.get(FactCandidate, candidate_id)
    if candidate is None:
        raise ReviewError(404, "Candidate not found")

    if candidate.status != "unverified":
        raise ReviewError(
            409, f"Only unverified facts can be edited (current status: {candidate.status})"
        )

    # Defence in depth: "Other" facts are always needs_amendment, so the check above covers them.
    if candidate.entity_type == "Other":
        raise ReviewError(409, "Facts without a matching type cannot be edited")

    if not isinstance(new_values, dict) or not new_values:
        raise ReviewError(422, "Values must be a non-empty object")

    errors = validate_entity(ontology, candidate.entity_type, new_values)
    if errors:
        raise ReviewError(422, "; ".join(errors))

    old_values = json.loads(candidate.values_json)
    if old_values == new_values:
        raise ReviewError(422, "Nothing to save: the values are unchanged")

    new_hash = content_hash(candidate.document_id, candidate.entity_type, new_values)

    # Explicit duplicate check, so the refusal is a clean 409 and not a database error
    duplicate = (
        db.query(FactCandidate.id)
        .filter(
            FactCandidate.document_id == candidate.document_id,
            FactCandidate.content_hash == new_hash,
            FactCandidate.id != candidate.id,
        )
        .first()
    )
    if duplicate:
        raise ReviewError(409, "The same fact already exists for this document")

    old_json = json.dumps(old_values, ensure_ascii=False)
    new_json = json.dumps(new_values, ensure_ascii=False)

    try:
        candidate.values_json = new_json
        candidate.content_hash = new_hash
        db.add(ReviewLog(
            candidate_id=candidate.id,
            action="edit",
            old_status="unverified",
            new_status="unverified",
            old_values=old_json,
            new_values=new_json,
            decided_by=user_id,
            decided_at=datetime.utcnow(),
        ))
        db.commit()
    except IntegrityError:
        # Backstop for two edits racing each other
        db.rollback()
        raise ReviewError(409, "The same fact already exists for this document")

    return candidate