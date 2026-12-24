import json
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from app.extraction.models import FactCandidate
from app.extraction.pipeline import content_hash
from app.ontology.registry import relationship_for, validate_entity
from .models import ReviewLog

OPEN = ("unverified", "needs_amendment", "amendment_accepted")


class ReviewError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _get(db, candidate_id: int) -> FactCandidate:
    c = db.get(FactCandidate, candidate_id)
    if c is None:
        raise ReviewError(404, "Candidate not found")
    return c


def _log(db, c, user_id, action, old_status, new_status, old_payload=None, new_payload=None):
    db.add(ReviewLog(
        candidate_id=c.id,
        action=action,
        old_status=old_status,
        new_status=new_status,
        old_values=json.dumps(old_payload, ensure_ascii=False) if old_payload is not None else None,
        new_values=json.dumps(new_payload, ensure_ascii=False) if new_payload is not None else None,
        decided_by=user_id,
        decided_at=datetime.utcnow(),
    ))


def _duplicate_values_exist(db, c, entity_type: str, values: dict) -> bool:
    """Duplicate = same type and same values in the same document (the quote is ignored)."""
    rows = db.query(FactCandidate).filter(
        FactCandidate.document_id == c.document_id,
        FactCandidate.entity_type == entity_type,
        FactCandidate.id != c.id,
    ).all()
    return any(json.loads(r.values_json) == values for r in rows)


def _commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ReviewError(409, "The same fact already exists for this document")


def approve_candidate(db, candidate_id: int, user) -> dict:
    user_id = user.id
    c = _get(db, candidate_id)
    if c.status != "unverified":
        raise ReviewError(409, f"Only unverified facts can be reviewed (current status: {c.status})")
    old = c.status
    c.status = "approved"
    _log(db, c, user_id, "approve", old, "approved")
    db.commit()
    return {"id": c.id, "status": c.status}


def reject_candidate(db, candidate_id: int, user) -> dict:
    user_id = user.id
    c = _get(db, candidate_id)
    if c.status not in OPEN:
        raise ReviewError(409, f"This fact cannot be rejected (current status: {c.status})")
    old = c.status
    c.status = "rejected"
    _log(db, c, user_id, "reject", old, "rejected")
    db.commit()
    return {"id": c.id, "status": c.status}


def reclassify(db, candidate_id: int, new_type: str, new_values: dict, user, ontology: dict) -> dict:
    """Change the type of one fact to an existing ontology type. Fixes a wrong LLM label
    for this fact only. The ontology itself does not change."""
    user_id = user.id
    c = _get(db, candidate_id)
    if c.status not in OPEN:
        raise ReviewError(409, f"This fact cannot be changed (current status: {c.status})")

    new_type = (new_type or "").strip()
    if not new_type or new_type == "Other":
        raise ReviewError(422, "Choose a real type from the ontology")
    if new_type not in ontology["entityTypes"]:
        raise ReviewError(422, f"Unknown type: {new_type}")
    if ontology["entityTypes"][new_type].get("abstract"):
        raise ReviewError(422, f"{new_type} is abstract and cannot be stored directly")

    rel = relationship_for(ontology, new_type)
    if rel is None:
        raise ReviewError(422, f"{new_type} cannot be linked to a resident")

    if not isinstance(new_values, dict) or not new_values:
        raise ReviewError(422, "Values must be a non-empty object")
    errors = validate_entity(ontology, new_type, new_values)
    if errors:
        raise ReviewError(422, "; ".join(errors))

    if _duplicate_values_exist(db, c, new_type, new_values):
        raise ReviewError(409, "The same fact already exists for this document")

    old_status = c.status
    old_payload = {"entity_type": c.entity_type, "values": json.loads(c.values_json)}
    c.entity_type = new_type
    c.relationship = rel
    c.values_json = json.dumps(new_values, ensure_ascii=False)
    c.content_hash = content_hash(c.document_id, new_type, new_values, c.excerpt)
    c.status = "unverified"
    c.reason = None
    c.suggested_type = None
    _log(db, c, user_id, "reclassify", old_status, "unverified",
         old_payload, {"entity_type": new_type, "values": new_values})
    _commit(db)
    return {"id": c.id, "status": c.status, "entity_type": c.entity_type,
            "relationship": c.relationship, "values": new_values}


def edit_candidate(db, candidate_id: int, new_values: dict, user, ontology: dict) -> FactCandidate:
    user_id = user.id
    c = _get(db, candidate_id)
    if c.status != "unverified":
        raise ReviewError(409, f"Only unverified facts can be edited (current status: {c.status})")
    if c.entity_type == "Other":
        raise ReviewError(409, "Facts without a matching type cannot be edited")
    if not isinstance(new_values, dict) or not new_values:
        raise ReviewError(422, "Values must be a non-empty object")

    errors = validate_entity(ontology, c.entity_type, new_values)
    if errors:
        raise ReviewError(422, "; ".join(errors))

    old_values = json.loads(c.values_json)
    if old_values == new_values:
        raise ReviewError(422, "Nothing to save: the values are unchanged")

    if _duplicate_values_exist(db, c, c.entity_type, new_values):
        raise ReviewError(409, "The same fact already exists for this document")

    c.values_json = json.dumps(new_values, ensure_ascii=False)
    c.content_hash = content_hash(c.document_id, c.entity_type, new_values, c.excerpt)
    _log(db, c, user_id, "edit", "unverified", "unverified", old_values, new_values)
    _commit(db)
    return c


def accept_amendment(db, candidate_id: int, user) -> dict:
    """Mark a fact as a proposed new type or field, then group it into its proposal right away."""
    from app.ontology.amendments import candidate_keys, current_version, propose
    from app.ontology.registry import load_ontology

    user_id = user.id
    c = _get(db, candidate_id)
    if c.status != "needs_amendment":
        raise ReviewError(409, f"Only needs-amendment facts can be accepted (current status: {c.status})")
    c.status = "amendment_accepted"
    _log(db, c, user_id, "accept_amendment", "needs_amendment", "amendment_accepted")
    db.commit()

    onto = load_ontology(current_version(db))
    keys = set(candidate_keys(onto, c))
    if keys:
        propose(db, user, only_keys=keys)
    return {"id": c.id, "status": c.status}