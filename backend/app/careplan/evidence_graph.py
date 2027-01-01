# app/careplan/evidence_graph.py
"""Turns Knowledge Graph rows into the evidence pack used by generation. No Neo4j call here."""
from datetime import datetime, timezone

from app.careplan.evidence import EvidenceItem, EvidencePack


def _values(r: dict) -> dict:
    v = {"value": r.get("value")}
    if r.get("subject_key"):
        v["subject"] = r["subject_key"]
    if r.get("frequency"):
        v["frequency"] = r["frequency"]
    return v


def build_pack_from_rows(rows: list[dict], resident_id: int,
                         required_types: list[str] | None = None) -> EvidencePack:
    pack = EvidencePack(resident_id=resident_id,
                        generated_at=datetime.now(timezone.utc).isoformat())

    for r in rows:
        valid_from = r.get("valid_from")
        valid_to = r.get("valid_to")
        pack.items.append(EvidenceItem(
            fact_id=int(r["fact_id"]),
            resident_id=resident_id,
            entity_type=r.get("entity_type") or "",
            values=_values(r),
            status="written",
            document_id=r.get("document_id"),
            document_name=r.get("document_name"),
            document_date=r.get("document_date"),
            source_kind=r.get("source_kind") or "upload",
            excerpt=r.get("excerpt"),
            excerpt_verified=bool(r.get("excerpt")),
            page=r.get("page"),
            effective_date=r.get("effective_date") or (valid_from[:10] if valid_from else None),
            ontology_version=r.get("ontology_version"),
            subject_key=r.get("subject_key"),
            is_historical=valid_to is not None,
            historical_note=f"Ended {valid_to[:10]}" if valid_to else None,
        ))

    for entity_type in required_types or []:
        if not any(i.entity_type == entity_type and not i.is_historical for i in pack.items):
            pack.gaps.append(f"No approved {entity_type} facts for this resident.")

    pack.items.sort(key=lambda i: (i.entity_type, i.effective_date or "", i.fact_id))
    return pack