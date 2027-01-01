# app/review/service.py
import json
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from app.extraction.models import FactCandidate
from app.extraction.pipeline import content_hash
from app.ontology.registry import relationship_for, validate_entity
from app.residents.models import Resident
from .models import ReviewLog
from app.graph.subject import (
    fact_shape,
    graph_key_field,
    linked_subject_predicate,
    relationship_target,
    subject_label_for,
)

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


# ---- Graph write (Ticket 8) ----

def _subject_for(c, onto) -> str | None:
    """
    The subject a fact is about, taken from what extraction stored on the candidate.
    - Types with a graphKey (Allergy) give their subject from their own field: return None here.
    - Types linked to another stored type (MedicationPrescription) need c.subject_key.
    - Types with no link (Hobby, Appointment, Medication) need no subject.
    """
    if graph_key_field(onto, c.entity_type):
        return None
    if linked_subject_predicate(onto, c.entity_type) is None:
        return None
    if not c.subject_key:
        raise ValueError(
            f"{c.entity_type} has no linked medicine recorded. "
            "Re-extract this document so the medicine name is stored, then approve again."
        )
    return c.subject_key


def _resident_name(db, resident_id: int) -> str | None:
    resident = db.get(Resident, resident_id)
    return resident.full_name if resident else None


def _valid_from(db, c) -> str | None:
    """The date the fact became true: the extracted date, else the document's date, else None."""
    if c.effective_date:
        return c.effective_date
    from app.documents.models import Document
    doc = db.get(Document, c.document_id)
    return doc.document_date if doc and doc.document_date else None


def write_graph_for(db, c, label_prefix: str = "") -> None:
    """Write one approved candidate to Neo4j, with its source details. Raises on failure."""
    from app.documents.models import Document
    from app.graph.writer import write_fact
    from app.ontology.amendments import current_version
    from app.ontology.registry import load_ontology

    onto = load_ontology(current_version(db))
    linked = _subject_for(c, onto)
    values = json.loads(c.values_json)
    shape = fact_shape(onto, c.entity_type, values, linked)
    if shape is None:
        raise ValueError(f"{c.entity_type} cannot be written to the graph (no value field or predicate)")
    predicate, value, subject = shape

    hub = subject_label_for(onto, c.entity_type) or relationship_target(onto, c.entity_type)

    doc = db.get(Document, c.document_id)
    provenance = {
        "excerpt": c.excerpt,
        "page": c.page,
        "document_id": c.document_id,
        "document_name": doc.filename if doc else None,
        "document_date": doc.document_date if doc else None,
        "effective_date": c.effective_date,
        "source_kind": "intake" if doc and doc.source_kind == "intake" else "upload",
    }

    write_fact(
        candidate_id=c.id,
        resident_id=c.resident_id,
        document_id=c.document_id,
        predicate=predicate,
        value=value,
        ontology_version=c.ontology_version or "",
        subject=subject,
        valid_from=_valid_from(db, c),
        frequency=values.get("frequency"),
        hub_label=hub,
        resident_name=_resident_name(db, c.resident_id),
        label_prefix=label_prefix,
        entity_type=c.entity_type,
        provenance=provenance,
    )

def approve_candidate(db, candidate_id: int, user, label_prefix: str = "") -> dict:
    user_id = user.id
    c = _get(db, candidate_id)
    if c.status != "unverified":
        raise ReviewError(409, f"Only unverified facts can be reviewed (current status: {c.status})")
    old = c.status
    c.status = "approved"
    _log(db, c, user_id, "approve", old, "approved")
    db.commit()

    try:
        write_graph_for(db, c, label_prefix=label_prefix)
        c.status = "written"
        _log(db, c, user_id, "graph_write", "approved", "written")
        db.commit()
        return {"id": c.id, "status": c.status, "graph_status": "written", "graph_error": None}
    except Exception as e:
        db.rollback()
        return {"id": c.id, "status": "approved", "graph_status": "failed", "graph_error": str(e)}


def retry_graph_write(db, candidate_id: int, user, label_prefix: str = "") -> dict:
    user_id = user.id
    c = _get(db, candidate_id)
    if c.status == "written":
        raise ReviewError(409, "This fact is already written to the graph")
    if c.status != "approved":
        raise ReviewError(409, f"Only approved facts can be written (current status: {c.status})")
    try:
        write_graph_for(db, c, label_prefix=label_prefix)
        c.status = "written"
        _log(db, c, user_id, "graph_write", "approved", "written")
        db.commit()
        return {"id": c.id, "status": "written", "graph_status": "written", "graph_error": None}
    except Exception as e:
        db.rollback()
        return {"id": c.id, "status": "approved", "graph_status": "failed", "graph_error": str(e)}

    
