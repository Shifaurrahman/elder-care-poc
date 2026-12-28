import hashlib
import json
from datetime import datetime

from app.ontology.registry import validate_entity, relationship_for
from .models import ExtractionRun, FactCandidate
from .prompt import build_prompt


def _clean_text(value):
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _normalise(text: str) -> str:
    return " ".join(text.split())


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_model_output(raw: str) -> list[dict]:
    """Turn Claude's reply into a list of fact dicts. Raises ValueError if the shape is wrong."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()

    data = json.loads(text)  # raises json.JSONDecodeError (a ValueError)
    if not isinstance(data, dict) or not isinstance(data.get("facts"), list):
        raise ValueError("Model output must be a JSON object with a 'facts' list")

    for item in data["facts"]:
        if (not isinstance(item, dict)
                or not isinstance(item.get("entity_type"), str)
                or not isinstance(item.get("values"), dict)):
            raise ValueError("Each fact needs 'entity_type' (text) and 'values' (object)")
    return data["facts"]


def content_hash(document_id: int, entity_type: str, values: dict,
                 excerpt: str | None = None, subject: str | None = None) -> str:
    payload = json.dumps(
        {
            "doc": document_id,
            "type": entity_type,
            "values": values,
            "subject": _normalise(subject) if subject else None,
            "excerpt": _normalise(excerpt) if excerpt else None,
        },
        sort_keys=True, ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()



def classify(ontology: dict, entity_type: str, values: dict) -> tuple[str, str | None]:
    """Return (status, reason) for one candidate."""
    errors = validate_entity(ontology, entity_type, values)
    structural = any(
        e.startswith("Unknown entity type") or "does not allow field" in e for e in errors
    )
    if structural:
        if entity_type == "Other":
            return "needs_amendment", "No matching type in the ontology yet"
        return "needs_amendment", "; ".join(errors)
    if errors:
        return "rejected", "; ".join(errors)
    if relationship_for(ontology, entity_type) is None:
        return "needs_amendment", f"No relationship from Resident to {entity_type} in the ontology"
    return "unverified", None


def _save_candidate(db, document, run_id, item, ontology, source_text) -> bool:
    entity_type = item["entity_type"].strip()
    values = item["values"]
    excerpt = _clean_text(item.get("excerpt"))
    confidence = _to_float(item.get("confidence"))
    subject = _clean_text(item.get("subject"))
    effective_date = _clean_text(item.get("effective_date"))

    digest = content_hash(document.id, entity_type, values, excerpt, subject)
    exists = (
        db.query(FactCandidate.id)
        .filter(FactCandidate.document_id == document.id,
                FactCandidate.content_hash == digest)
        .first()
    )
    if exists:
        return False

    if excerpt is None:
        status, reason = "rejected", "Missing source quote (excerpt)"
    elif confidence is None or not (0 <= confidence <= 1):
        status, reason = "rejected", "Missing or invalid confidence (must be 0 to 1)"
    else:
        status, reason = classify(ontology, entity_type, values)
        if status == "unverified" and _normalise(excerpt) not in _normalise(source_text):
            status, reason = "needs_review", "Quote not found in the document text"

    db.add(FactCandidate(
        document_id=document.id,
        resident_id=document.resident_id,
        extraction_run_id=run_id,
        entity_type=entity_type,
        relationship=relationship_for(ontology, entity_type),
        values_json=json.dumps(values, ensure_ascii=False),
        excerpt=excerpt,
        excerpt_verified=bool(excerpt) and _normalise(excerpt) in _normalise(source_text),
        page=_to_int(item.get("page")),
        confidence=confidence,
        status=status,
        reason=reason,
        content_hash=digest,
        ontology_version=ontology["ontology"]["version"],
        suggested_type=_clean_text(item.get("suggested_type")) if entity_type == "Other" else None,
        subject_key=subject,
        effective_date=effective_date,
    ))
    return True


def _finish(db, run_id, status, created, skipped, error=None):
    run = db.get(ExtractionRun, run_id)
    run.status = status
    run.candidates_found = created
    run.skipped_duplicates = skipped
    run.error = error
    run.finished_at = datetime.utcnow()
    db.commit()
    return run


def run_extraction(db, document, call_model, model_name, ontology, requested_by=None):
    """
    Read a document's text, ask the model for facts, validate and save candidates.
    All candidates from one run are saved together, or none are.
    call_model: function(prompt) -> reply text. Tests pass a fake one.
    """
    run = ExtractionRun(
        document_id=document.id,
        requested_by=requested_by,
        model=model_name,
        ontology_version=ontology["ontology"]["version"],
        status="processing",
        candidates_found=0,
        skipped_duplicates=0,
    )
    db.add(run)
    db.commit()
    run_id = run.id

    try:
        source_text = (document.extracted_text or "").strip()
        if not source_text:
            return _finish(db, run_id, "completed", 0, 0)

        raw = call_model(build_prompt(ontology, source_text))
        items = parse_model_output(raw)

        created, skipped = 0, 0
        for item in items:
            if _save_candidate(db, document, run_id, item, ontology, source_text):
                created += 1
            else:
                skipped += 1

        db.commit()
        return _finish(db, run_id, "completed", created, skipped)

    except Exception as exc:
        db.rollback()  # discard any candidates from this run
        return _finish(db, run_id, "failed", 0, 0, error=str(exc)[:500])


