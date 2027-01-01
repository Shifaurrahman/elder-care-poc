# app/graph/writer.py
import re
from datetime import datetime, timezone

from app.graph.client import get_driver


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _as_iso(value: str | None) -> str:
    """'2026-12-15' -> '2026-12-15T00:00:00+00:00'. A full timestamp is kept. Missing -> now."""
    if not value:
        return _now()
    if len(value) == 10:
        return f"{value}T00:00:00+00:00"
    return value


def normalise_subject(name: str) -> str:
    """'Amlodipine ' and 'amlodipine' become the same key (G8.15)."""
    return re.sub(r"\s+", " ", (name or "")).strip().lower()


def _apply_timeline(tx, label_prefix, resident_id, fact_id, predicate, subject_key, value, now):
    """
    One timeline per subject, ordered by valid_from (the date the fact became true).
    - New fact is later than the current one: the current fact is closed at the new date.
    - New fact is earlier than the current one (entered late): it is history, closed
      when the current fact began. The current fact is not changed.
    """
    p = label_prefix
    current = tx.run(f"""
        MATCH (:{p}Resident {{resident_id: $rid}})-[:HAS_FACT]->(cur:{p}Fact)
        WHERE cur.id <> $fid AND cur.predicate = $pred AND cur.subject_key = $sk
          AND cur.valid_to IS NULL AND cur.value <> $value
        RETURN cur.id AS id, cur.valid_from AS valid_from
    """, rid=resident_id, fid=fact_id, pred=predicate, sk=subject_key, value=value).data()

    for row in current:
        if row["valid_from"] > now:
            tx.run(f"""
                MATCH (new:{p}Fact {{id: $fid}}), (cur:{p}Fact {{id: $cid}})
                SET new.valid_to = cur.valid_from
                MERGE (cur)-[:SUPERSEDES]->(new)
            """, fid=fact_id, cid=row["id"]).consume()
        else:
            tx.run(f"""
                MATCH (new:{p}Fact {{id: $fid}}), (cur:{p}Fact {{id: $cid}})
                SET cur.valid_to = $now
                MERGE (new)-[:SUPERSEDES]->(cur)
            """, fid=fact_id, cid=row["id"], now=now).consume()


def _set_provenance(tx, label_prefix, fact_id, entity_type, prov):
    """Store source details on the Fact node. Runs on new and existing facts (rebuild refreshes them)."""
    tx.run(f"""
        MATCH (f:{label_prefix}Fact {{id: $fid}})
        SET f.entity_type = coalesce($et, f.entity_type),
            f.excerpt = $excerpt,
            f.page = $page,
            f.document_id = $document_id,
            f.document_name = $document_name,
            f.document_date = $document_date,
            f.effective_date = $effective_date,
            f.source_kind = $source_kind
    """, fid=fact_id, et=entity_type,
         excerpt=prov.get("excerpt"), page=prov.get("page"),
         document_id=prov.get("document_id"), document_name=prov.get("document_name"),
         document_date=prov.get("document_date"), effective_date=prov.get("effective_date"),
         source_kind=prov.get("source_kind")).consume()


def write_fact(candidate_id: int, resident_id: int, document_id: int, predicate: str,
               value: str, ontology_version: str, subject: str | None = None,
               valid_from: str | None = None, label_prefix: str = "",
               hub_label: str | None = None, resident_name: str | None = None,
               frequency: str | None = None, entity_type: str | None = None,
               provenance: dict | None = None) -> bool:
    """
    Write one approved fact in one transaction.
    Same value already current for this subject: no new Fact, but provenance is refreshed.
    Otherwise the subject's timeline is updated by date, and the hub and item are created.
    Returns True if a new Fact node was created.
    """
    fact_id = str(candidate_id)
    subject_key = normalise_subject(subject) if subject else None
    item_name = subject or value
    item_key = subject_key or normalise_subject(value)
    now = _as_iso(valid_from)
    recorded = _now()
    prov = dict(provenance or {})
    prov.setdefault("document_id", document_id)

    dup_q = f"""
    MATCH (r:{label_prefix}Resident {{resident_id: $resident_id}})-[:HAS_FACT]->(old:{label_prefix}Fact)
    WHERE old.id <> $fact_id
      AND old.predicate = $predicate
      AND coalesce(old.subject_key, '') = coalesce($subject_key, '')
      AND old.value = $value
      AND old.valid_to IS NULL
    RETURN old.id AS id LIMIT 1
    """

    create_q = f"""
    MERGE (r:{label_prefix}Resident {{resident_id: $resident_id}})
      ON CREATE SET r.name = $resident_name
      ON MATCH SET r.name = coalesce(r.name, $resident_name)
    MERGE (d:{label_prefix}Document {{document_id: $document_id}})
    MERGE (f:{label_prefix}Fact {{id: $fact_id}})
      ON CREATE SET f.created = true,
                    f.predicate = $predicate,
                    f.value = $value,
                    f.subject_key = $subject_key,
                    f.frequency = $frequency,
                    f.valid_from = $now,
                    f.valid_to = null,
                    f.recorded_at = $recorded,
                    f.verification = 'approved',
                    f.ontology_version = $ontology_version
      ON MATCH SET f.created = false
    MERGE (r)-[:HAS_FACT]->(f)
    MERGE (f)-[:FROM]->(d)
    RETURN f.created AS created
    """

    hub_q = f"""
    MATCH (r:{label_prefix}Resident {{resident_id: $resident_id}})
    MERGE (h:{label_prefix}Hub {{resident_id: $resident_id, type: $hub_label}})
      ON CREATE SET h.name = $hub_label
    MERGE (r)-[:HAS_HUB]->(h)
    MERGE (i:{label_prefix}Item {{resident_id: $resident_id, type: $hub_label, key: $item_key}})
      ON CREATE SET i.name = $item_name
    MERGE (h)-[:HAS_ITEM]->(i)
    WITH i
    MATCH (f:{label_prefix}Fact {{id: $fact_id}})
    MERGE (f)-[:ABOUT]->(i)
    """

    with get_driver().session() as session:
        def work(tx):
            dup = tx.run(
                dup_q, resident_id=resident_id, fact_id=fact_id, predicate=predicate,
                subject_key=subject_key, value=value,
            ).single()
            if dup is not None:
                _set_provenance(tx, label_prefix, fact_id, entity_type, prov)
                return False

            created = tx.run(
                create_q, resident_id=resident_id, resident_name=resident_name,
                document_id=document_id, fact_id=fact_id, predicate=predicate,
                value=value, subject_key=subject_key, frequency=frequency,
                now=now, recorded=recorded, ontology_version=ontology_version,
            ).single()["created"]

            _set_provenance(tx, label_prefix, fact_id, entity_type, prov)

            if created and subject_key is not None:
                _apply_timeline(tx, label_prefix, resident_id, fact_id,
                                predicate, subject_key, value, now)

            if hub_label:
                tx.run(hub_q, resident_id=resident_id, hub_label=hub_label,
                       item_key=item_key, item_name=item_name, fact_id=fact_id).consume()
            return created

        return bool(session.execute_write(work))