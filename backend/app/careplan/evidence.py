# app/careplan/evidence.py
"""
Evidence pack for care plan generation (stage 1 of the configurable skill ticket).

Only approved or written facts count as confirmed evidence. Everything else is
counted in `excluded`, so the reviewer can see what was left out and why.
Source text is referenced, never treated as an instruction.
"""
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from app.documents.models import Document
from app.extraction.models import FactCandidate

CONFIRMED = ("approved", "written")


@dataclass
class EvidenceItem:
    fact_id: int
    resident_id: int
    entity_type: str
    values: dict
    status: str
    document_id: int | None
    document_name: str | None
    document_date: str | None
    source_kind: str                 # "upload" or "intake"
    excerpt: str | None
    excerpt_verified: bool
    page: int | None
    effective_date: str | None
    ontology_version: str | None
    subject_key: str | None
    is_historical: bool = False
    historical_note: str | None = None


@dataclass
class EvidencePack:
    resident_id: int
    generated_at: str
    items: list[EvidenceItem] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    excluded: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "resident_id": self.resident_id,
            "generated_at": self.generated_at,
            "items": [asdict(i) for i in self.items],
            "gaps": self.gaps,
            "excluded": self.excluded,
        }


def _to_item(db, row: FactCandidate) -> EvidenceItem:
    doc = db.get(Document, row.document_id) if row.document_id else None
    return EvidenceItem(
        fact_id=row.id,
        resident_id=row.resident_id,
        entity_type=row.entity_type,
        values=json.loads(row.values_json),
        status=row.status,
        document_id=row.document_id,
        document_name=doc.filename if doc else None,
        document_date=doc.document_date if doc else None,
        source_kind="intake" if doc and doc.source_kind == "intake" else "upload",
        excerpt=row.excerpt,
        excerpt_verified=bool(row.excerpt_verified),
        page=row.page,
        effective_date=row.effective_date,
        ontology_version=row.ontology_version,
        subject_key=row.subject_key,
    )


def _date_order(item: EvidenceItem) -> tuple:
    return (item.effective_date or item.document_date or "", item.fact_id)


def build_evidence_pack(db, resident_id: int, required_types: list[str] | None = None) -> EvidencePack:
    pack = EvidencePack(
        resident_id=resident_id,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )

    rows = db.query(FactCandidate).filter(FactCandidate.resident_id == resident_id).all()
    for row in rows:
        if row.status not in CONFIRMED:
            pack.excluded[row.status] = pack.excluded.get(row.status, 0) + 1
            continue
        pack.items.append(_to_item(db, row))

    # Within one subject (for example Amlodipine), only the latest value is current.
    # Earlier values stay in the pack, labelled as historical.
    groups: dict[tuple, list[EvidenceItem]] = {}
    for item in pack.items:
        if item.subject_key:
            groups.setdefault((item.entity_type, item.subject_key), []).append(item)
    for group in groups.values():
        group.sort(key=_date_order)
        latest = group[-1]
        for old in group[:-1]:
            old.is_historical = True
            old.historical_note = f"Replaced by a later value ({latest.values})"

    # Gaps: a required type with no confirmed evidence is shown, never filled in
    for entity_type in required_types or []:
        if not any(i.entity_type == entity_type and not i.is_historical for i in pack.items):
            pack.gaps.append(f"No approved {entity_type} facts for this resident.")

    pack.items.sort(key=lambda i: (i.entity_type, _date_order(i)))
    return pack