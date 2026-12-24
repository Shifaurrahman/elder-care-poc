import copy
import json
import re
from datetime import UTC, datetime

from app.documents.models import Document
from app.extraction.models import FactCandidate
from app.extraction.pipeline import content_hash, run_extraction
from app.ontology.jsonld import to_jsonld
from app.ontology.registry import (
    ONTOLOGY_DIR, OntologyError, active_version, load_ontology, ontology_file,
    relationship_for, resolve_attributes, validate_entity,
)
from app.review.models import ReviewLog
from .models import ActiveOntology, AmendmentEvidence, OntologyAmendment, OntologyVersion

# Never a type. Cannot be approved by anyone.
NOT_A_TYPE = {
    "Age": "Age is calculated from the date of birth (Ticket 8b). It is not stored as a type.",
}

# Excluded by policy. A care manager may approve only with an explicit override.
POLICY_OVERRIDE = {
    "Occupation": "The Core ontology excludes occupations from personal information.",
}

OPEN_STATUSES = ("needs_amendment", "amendment_accepted")
ALLOWED_FIELD_TYPES = ["string", "text", "date", "datetime", "integer", "decimal",
                       "boolean", "object", "uuid", "CodeableConcept", "Quantity"]
FIELD_NAME = re.compile(r"[a-z][A-Za-z0-9]*")
RELATIONSHIP_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]*")


def _now() -> datetime:
    """Current UTC time as a naive datetime, matching the existing database rows."""
    return datetime.now(UTC).replace(tzinfo=None)


class AmendmentError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _identifier(text: str | None) -> str:
    words = re.findall(r"[A-Za-z0-9]+", text or "")
    name = "".join(w[:1].upper() + w[1:] for w in words)
    return name if name and name[0].isalpha() else "Unclassified"


def _version_key(version: str) -> tuple[int, ...]:
    """'1.10.0' -> (1, 10, 0), so versions compare by number, not by text."""
    return tuple(int(part) for part in version.split("."))


def group_key(c: FactCandidate) -> str:
    if c.entity_type == "Other":
        return _identifier(c.suggested_type) if c.suggested_type else "Unclassified"
    return c.entity_type


def candidate_keys(ontology: dict, c: FactCandidate) -> list[str]:
    """
    Proposal keys a fact contributes to.
      'Hobby'            a whole new type
      'Allergy.nickname' a new field on an existing type
    """
    if c.status not in OPEN_STATUSES:
        return []
    if c.entity_type == "Other":
        return [group_key(c)]
    if (c.reason or "").startswith("Unknown entity type"):
        return [c.entity_type]
    if c.entity_type in ontology["entityTypes"]:
        known = resolve_attributes(ontology, c.entity_type)
        return [f"{c.entity_type}.{k}" for k in json.loads(c.values_json) if k not in known]
    return []


def current_version(db) -> str:
    row = db.get(ActiveOntology, 1)
    return row.version if row else active_version()


def _next_version(existing: list[str], base: str) -> str:
    major, minor, _ = base.split(".")
    minors = [int(v.split(".")[1]) for v in existing if v.split(".")[0] == major]
    return f"{major}.{max([int(minor)] + minors) + 1}.0"


def _default_attributes(members: list[FactCandidate]) -> dict[str, str]:
    """
    Fields for a new type: only those every member has. A field used by just some
    members is not a property of the type, so those members stay waiting.
    """
    if not members:
        return {"text": "string"}
    first = list(json.loads(members[0].values_json))
    common = set(first)
    for c in members[1:]:
        common &= set(json.loads(c.values_json))
    ordered = [k for k in first if k in common]
    return {n: "string" for n in ordered} or {"text": "string"}


def _already_in_version(key: str, ontology: dict) -> bool:
    if "." in key:
        target, field = key.split(".", 1)
        return target not in ontology["entityTypes"] or field in resolve_attributes(ontology, target)
    return key in ontology["entityTypes"]


def _new_proposal(db, key: str, members: list[FactCandidate], user) -> OntologyAmendment:
    if "." in key:
        target, field = key.split(".", 1)
        change = {
            "kind": "add_field",
            "target": target,
            "field": field,
            "type": "string",
            "description": f"Proposed from extraction: {field} on {target}",
        }
        entity_name, relationship = target, ""
        reason = f"{len(members)} extracted fact(s) use '{field}', which {target} does not allow"
    else:
        name = _identifier(key)
        change = {
            "kind": "add_type",
            "description": f"Proposed from extraction: {key}",
            "attributes": _default_attributes(members),
        }
        entity_name, relationship = name, f"has{name}"
        reason = f"{len(members)} extracted fact(s) have no matching type: {key}"

    amend = OntologyAmendment(
        status="pending",
        suggested_type=key,
        entity_name=entity_name,
        relationship_name=relationship,
        change_json=json.dumps(change, ensure_ascii=False),
        reason=reason,
        proposed_by=user.id,
    )
    db.add(amend)
    db.flush()
    return amend


def propose(db, user, directory=ONTOLOGY_DIR, only_keys: set[str] | None = None) -> list[OntologyAmendment]:
    """Group open facts into proposals. only_keys limits the work to those proposal keys."""
    onto = load_ontology(current_version(db), directory)

    groups: dict[str, list[FactCandidate]] = {}
    for c in db.query(FactCandidate).all():
        for key in candidate_keys(onto, c):
            if only_keys is None or key in only_keys:
                groups.setdefault(key, []).append(c)

    result = []
    for key, members in groups.items():
        if _already_in_version(key, onto):
            continue

        amend = db.query(OntologyAmendment).filter_by(suggested_type=key, status="pending").first()
        if amend is None:
            amend = _new_proposal(db, key, members, user)

        linked = {
            link.candidate_id
            for link in db.query(AmendmentEvidence).filter_by(amendment_id=amend.id)
        }
        for c in members:
            if c.id not in linked:
                db.add(AmendmentEvidence(amendment_id=amend.id, candidate_id=c.id))
        result.append(amend)

    db.commit()
    return result


def evidence(db, amendment_id: int) -> list[dict]:
    """Excerpts and documents linked to a proposal, for the evidence panel."""
    if db.get(OntologyAmendment, amendment_id) is None:
        raise AmendmentError(404, "Proposal not found")

    rows = []
    links = db.query(AmendmentEvidence).filter_by(amendment_id=amendment_id).all()
    for link in links:
        c = db.get(FactCandidate, link.candidate_id)
        doc = db.get(Document, c.document_id)
        rows.append({
            "candidate_id": c.id,
            "document_id": doc.id,
            "filename": doc.filename,
            "excerpt": c.excerpt,
            "page": c.page,
        })
    return rows


def reprocess(db, document_ids, user, call_model, model_name, directory=ONTOLOGY_DIR) -> list[dict]:
    """
    Re-run extraction on the selected documents under the active ontology.
    Manual only: the caller chooses the documents. Approved facts are not changed.
    """
    if not document_ids:
        raise AmendmentError(422, "Select at least one document to reprocess")

    # Check every document before running any extraction, so a bad ID
    # cannot leave the batch half done.
    docs = []
    for doc_id in dict.fromkeys(document_ids):  # drop duplicates, keep order
        doc = db.get(Document, doc_id)
        if doc is None:
            raise AmendmentError(404, f"Document {doc_id} not found")
        docs.append(doc)

    onto = load_ontology(current_version(db), directory)
    results = []
    for doc in docs:
        run = run_extraction(db, doc, call_model, model_name, onto, requested_by=user.id)
        results.append({
            "document_id": doc.id,
            "run_id": run.id,
            "status": run.status,
            "candidates_found": run.candidates_found,
            "skipped_duplicates": run.skipped_duplicates,
            "error": run.error,
        })
    return results


def _type_change(amendment, base, change, overrides, active):
    entity_name = _identifier(overrides.get("entity_name") or amendment.entity_name)
    relationship = overrides.get("relationship_name") or amendment.relationship_name
    description = overrides.get("description") or change["description"]
    attributes = overrides.get("attributes") or change["attributes"]
    required = overrides.get("required") or []

    if not RELATIONSHIP_NAME.fullmatch(relationship):
        raise AmendmentError(
            422, f"Relationship name '{relationship}' must be letters and digits, starting with a letter"
        )
    if entity_name in base["entityTypes"]:
        raise AmendmentError(422, f"{entity_name} already exists in version {active}")
    if any(r["name"] == relationship for r in base["relationshipTypes"]):
        raise AmendmentError(422, f"Relationship {relationship} already exists in version {active}")
    if not attributes or not all(isinstance(v, str) for v in attributes.values()):
        raise AmendmentError(422, "Attributes must be a non-empty map of field name to type")
    missing = [f for f in required if f not in attributes]
    if missing:
        raise AmendmentError(422, f"Required fields must also be listed in Fields: {', '.join(missing)}")

    data = copy.deepcopy(base)
    data["entityTypes"][entity_name] = {
        "extends": "Entity",
        "temporal": True,
        "description": description,
        "attributes": attributes,
    }
    data["relationshipTypes"].append(
        {"name": relationship, "source": "Resident", "target": entity_name, "temporal": True}
    )
    if required:
        data.setdefault("requiredFields", {})[entity_name] = required
    return data, entity_name, relationship


def _field_change(amendment, base, change, overrides):
    target = _identifier(overrides.get("entity_name") or change["target"])
    field = (overrides.get("field_name") or change["field"]).strip()
    ftype = (overrides.get("field_type") or change.get("type") or "string").strip()

    if target not in base["entityTypes"]:
        raise AmendmentError(422, f"{target} is not in the ontology")
    if base["entityTypes"][target].get("abstract"):
        raise AmendmentError(422, f"{target} is abstract and cannot take new fields")
    if not FIELD_NAME.fullmatch(field):
        raise AmendmentError(
            422, "Field names must start with a lowercase letter and use only letters and digits"
        )
    if field in resolve_attributes(base, target):
        raise AmendmentError(422, f"{target} already has a field '{field}'")
    if ftype not in ALLOWED_FIELD_TYPES:
        raise AmendmentError(422, f"Type must be one of: {', '.join(ALLOWED_FIELD_TYPES)}")

    data = copy.deepcopy(base)
    data["entityTypes"][target].setdefault("attributes", {})[field] = ftype
    return data, target, ""


def _commit_version(db, amendment, user, data, new_version, path, directory, entity_name, relationship):
    path.write_text(json.dumps(to_jsonld(data), indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        load_ontology(new_version, directory)
    except OntologyError as e:
        path.unlink(missing_ok=True)
        raise AmendmentError(422, f"Proposed version fails validation: {e}")

    try:
        db.add(OntologyVersion(version=new_version, file_name=path.name, status="approved"))
        amendment.status = "approved"
        amendment.entity_name = entity_name
        amendment.relationship_name = relationship
        amendment.new_version = new_version
        amendment.decided_by = user.id
        amendment.decided_at = _now()
        db.commit()
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise
    return new_version


def approve(db, amendment: OntologyAmendment, user, overrides: dict | None = None,
            directory=ONTOLOGY_DIR) -> str:
    overrides = overrides or {}

    if amendment.status != "pending":
        raise AmendmentError(
            409, f"Only pending proposals can be approved (current status: {amendment.status})"
        )

    change = json.loads(amendment.change_json)
    is_field = change.get("kind") == "add_field"

    if not is_field:
        if amendment.suggested_type in NOT_A_TYPE:
            raise AmendmentError(422, NOT_A_TYPE[amendment.suggested_type])
        if amendment.suggested_type in POLICY_OVERRIDE and not overrides.get("policy_override"):
            raise AmendmentError(
                422,
                f"{POLICY_OVERRIDE[amendment.suggested_type]} Tick 'override' to approve anyway.",
            )

    active = current_version(db)

    # Block only if an approved version is NEWER than the active one.
    # Compare by number, not text, so 1.10.0 > 1.9.0.
    newer_waiting = [
        v for v in db.query(OntologyVersion).filter(OntologyVersion.status == "approved").all()
        if _version_key(v.version) > _version_key(active)
    ]
    if newer_waiting:
        newest = max(newer_waiting, key=lambda v: _version_key(v.version))
        raise AmendmentError(
            409,
            f"Version {newest.version} is approved but not active. "
            "Activate it before approving another change.",
        )

    base = load_ontology(active, directory)
    if is_field:
        data, entity_name, relationship = _field_change(amendment, base, change, overrides)
    else:
        data, entity_name, relationship = _type_change(amendment, base, change, overrides, active)

    new_version = _next_version([v.version for v in db.query(OntologyVersion).all()], active)
    path = ontology_file(new_version, directory)
    if path.exists():
        raise AmendmentError(409, f"{path.name} already exists")

    data["ontology"]["version"] = new_version
    data["ontology"]["status"] = "approved"
    return _commit_version(db, amendment, user, data, new_version, path, directory,
                           entity_name, relationship)


def reject(db, amendment: OntologyAmendment, user) -> None:
    if amendment.status != "pending":
        raise AmendmentError(
            409, f"Only pending proposals can be rejected (current status: {amendment.status})"
        )
    amendment.status = "rejected"
    amendment.decided_by = user.id
    amendment.decided_at = _now()
    db.commit()


def activate(db, version: str, user, directory=ONTOLOGY_DIR) -> int:
    """Make a version active, mark the others, then move waiting facts. Returns how many moved."""
    try:
        onto = load_ontology(version, directory)
    except OntologyError as e:
        raise AmendmentError(422, str(e))

    user_id = user.id
    row = db.get(ActiveOntology, 1)
    if row is None:
        row = ActiveOntology(id=1)
        db.add(row)
    row.version = version
    row.activated_by = user_id
    row.activated_at = datetime.utcnow()

    # Every version other than the active one becomes superseded or stays approved.
    for v in db.query(OntologyVersion).all():
        if v.version == version:
            v.status = "active"
        elif v.status == "active":
            v.status = "superseded"
        # approved versions stay approved (not yet activated, so not history)
    db.commit()

    return apply_active_version(db, user_id, onto)


def _target_for(onto: dict, c: FactCandidate) -> str | None:
    """The type a waiting fact belongs to under this ontology, or None if it still does not fit."""
    if c.entity_type == "Other":
        if not c.suggested_type:
            return None
        name = _identifier(c.suggested_type)
    else:
        name = c.entity_type
    spec = onto["entityTypes"].get(name)
    if spec is None or spec.get("abstract"):
        return None
    return name


def apply_active_version(db, user_id: int, onto: dict) -> int:
    """
    Move waiting facts into the active ontology, so nurses do not accept each one again.
    A fact moves only if its type now exists and its values pass validation.
    Approved and rejected facts are never touched. Returns how many facts moved.
    """
    moved = 0
    waiting = db.query(FactCandidate).filter(FactCandidate.status.in_(OPEN_STATUSES)).all()

    for c in waiting:
        target = _target_for(onto, c)
        if target is None:
            continue

        values = json.loads(c.values_json)
        if validate_entity(onto, target, values):
            continue

        relationship = relationship_for(onto, target)
        if relationship is None:
            continue

        # Same key as pipeline.py: document, type and values (no excerpt).
        digest = content_hash(c.document_id, target, values)
        duplicate = db.query(FactCandidate.id).filter(
            FactCandidate.document_id == c.document_id,
            FactCandidate.content_hash == digest,
            FactCandidate.id != c.id,
        ).first()
        if duplicate:
            continue

        old_status, old_type = c.status, c.entity_type
        c.entity_type = target
        c.relationship = relationship
        c.content_hash = digest
        c.status = "unverified"
        c.reason = None

        db.add(ReviewLog(
            candidate_id=c.id,
            action="ontology_update",
            old_status=old_status,
            new_status="unverified",
            old_values=json.dumps({"entity_type": old_type}, ensure_ascii=False),
            new_values=json.dumps({"entity_type": target, "values": values}, ensure_ascii=False),
            decided_by=user_id,
            decided_at=_now(),
        ))
        moved += 1

    db.commit()
    return moved