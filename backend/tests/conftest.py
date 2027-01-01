# tests/conftest.py
import json

import pytest

from app.careplan import generate as gen
from app.extraction.models import FactCandidate


def _fake_graph_rows(db, resident_id, entity_types):
    """
    Test stand-in for the Knowledge Graph. Same row shape as the real query.
    Reads approved facts from SQLite, and ends older values of the same subject,
    like the Knowledge Graph timeline does.
    """
    rows = []
    found = db.query(FactCandidate).filter(
        FactCandidate.resident_id == resident_id,
        FactCandidate.entity_type.in_(entity_types),
        FactCandidate.status.in_(["approved", "written"]),
    ).all()

    for r in found:
        v = json.loads(r.values_json)
        rows.append({
            "fact_id": str(r.id),
            "entity_type": r.entity_type,
            "value": v.get("dose") or v.get("substance") or v.get("name"),
            "subject_key": r.subject_key,
            "frequency": v.get("frequency"),
            "valid_from": f"{r.effective_date or '2026-12-01'}T00:00:00+00:00",
            "valid_to": None,
            "excerpt": r.excerpt,
            "page": r.page,
            "document_id": r.document_id,
            "document_name": "profile.pdf",
            "document_date": "2026-12-01",
            "effective_date": r.effective_date,
            "source_kind": "upload",
            "ontology_version": r.ontology_version,
        })

    groups = {}
    for row in rows:
        if row["subject_key"]:
            groups.setdefault((row["entity_type"], row["subject_key"]), []).append(row)
    for group in groups.values():
        group.sort(key=lambda x: x["valid_from"])
        for old in group[:-1]:
            old["valid_to"] = group[-1]["valid_from"]

    return rows


@pytest.fixture(autouse=True)
def fake_knowledge_graph(monkeypatch):
    monkeypatch.setattr(gen, "fetch_rows", lambda db, rid, types: _fake_graph_rows(db, rid, types))