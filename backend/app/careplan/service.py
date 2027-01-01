# app/careplan/service.py
from datetime import datetime

from app.careplan.models import SkillVersion
from app.careplan.skills import SHARED_NAMES, load_all, parse_title, types_for_retrieval


class SkillError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _known_types(db) -> set[str]:
    """Ontology types a category may read: the active version's storable types."""
    from app.extraction.prompt import storable_types
    from app.ontology.amendments import current_version
    from app.ontology.registry import load_ontology
    return set(storable_types(load_ontology(current_version(db))))


def sync_from_files(db) -> dict:
    """
    Compare the files with the stored versions. A changed file creates a new DRAFT.
    An unchanged file creates nothing. Approved rows are never modified here.
    A category naming an unknown ontology type becomes INVALID.
    """
    known = _known_types(db)
    created, unchanged, invalid = [], [], []
    for skill in load_all(known_types=known):
        existing = (db.query(SkillVersion)
                    .filter_by(category=skill.category, content_hash=skill.content_hash)
                    .first())
        if existing:
            unchanged.append(skill.category)
            continue

        status = "draft" if skill.is_valid else "invalid"
        row = SkillVersion(
            category=skill.category,
            version_label=skill.version_label,
            content=skill.content,
            content_hash=skill.content_hash,
            status=status,
            validation_errors="; ".join(skill.errors) or None,
        )
        db.add(row)
        db.flush()
        (created if skill.is_valid else invalid).append(
            {"category": skill.category, "id": row.id, "errors": skill.errors})

    db.commit()
    return {"created": created, "unchanged": unchanged, "invalid": invalid}


def approve(db, version_id: int, user) -> SkillVersion:
    row = db.get(SkillVersion, version_id)
    if row is None:
        raise SkillError(404, "Skill version not found")
    if row.status == "approved":
        raise SkillError(409, "This version is already approved")
    if row.status == "invalid":
        raise SkillError(422, f"Invalid skill cannot be approved: {row.validation_errors}")
    if row.status != "draft":
        raise SkillError(409, f"Only draft versions can be approved (current: {row.status})")

    for old in (db.query(SkillVersion)
                .filter_by(category=row.category, status="approved").all()):
        old.status = "superseded"

    row.status = "approved"
    row.approved_by = user.id
    row.approved_at = datetime.utcnow()
    db.commit()
    return row


def active_version(db, category: str) -> SkillVersion | None:
    return (db.query(SkillVersion)
            .filter_by(category=category, status="approved")
            .first())


def approved_categories(db) -> list[dict]:
    """Categories the Care plan tab can generate. Shared rule files are not listed."""
    out = []
    for r in db.query(SkillVersion).filter_by(status="approved").all():
        if r.category in SHARED_NAMES:
            continue
        out.append({
            "category": r.category,
            "title": parse_title(r.content) or r.category,
            "version_label": r.version_label,
            "skill_version_id": r.id,
            "types": types_for_retrieval(r.content),
        })
    return sorted(out, key=lambda x: x["category"])