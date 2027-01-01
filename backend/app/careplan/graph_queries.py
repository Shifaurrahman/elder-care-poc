# app/careplan/graph_queries.py
"""
Predefined Knowledge Graph queries for care plan generation.
Engineers own and review these. Care experts edit only the skill .md files.
"""
from app.graph.client import get_driver


class GraphUnavailable(Exception):
    """Neo4j could not be read. Generation must stop, not fall back to another source."""


CURRENT_AND_HISTORY = """
MATCH (r:Resident {resident_id: $rid})-[:HAS_FACT]->(f:Fact)
WHERE f.entity_type IN $types
  AND f.verification IN ['approved', 'written']
RETURN f.id AS fact_id, f.entity_type AS entity_type, f.predicate AS predicate,
       f.value AS value, f.subject_key AS subject_key, f.frequency AS frequency,
       f.valid_from AS valid_from, f.valid_to AS valid_to,
       f.excerpt AS excerpt, f.page AS page,
       f.document_id AS document_id, f.document_name AS document_name,
       f.document_date AS document_date, f.effective_date AS effective_date,
       f.source_kind AS source_kind, f.ontology_version AS ontology_version
ORDER BY f.entity_type, f.subject_key, f.valid_from
"""


def fetch_rows(db, resident_id: int, entity_types: list[str]) -> list[dict]:
    """Read from Neo4j. `db` is accepted so tests can swap in a fake; it is not used here."""
    if not entity_types:
        return []
    try:
        with get_driver().session() as s:
            return [dict(r) for r in s.run(CURRENT_AND_HISTORY, rid=resident_id, types=entity_types)]
    except Exception as e:
        raise GraphUnavailable(f"Knowledge Graph unavailable: {e}") from e