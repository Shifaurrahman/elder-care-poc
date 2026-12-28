from app.graph.client import get_driver


def _run(q: str, **params) -> list[dict]:
    with get_driver().session() as s:
        return [dict(r) for r in s.run(q, **params)]


def current_facts(resident_id: int, label_prefix: str = "") -> list[dict]:
    q = f"""
    MATCH (r:{label_prefix}Resident {{resident_id: $rid}})-[:HAS_FACT]->(f:{label_prefix}Fact)
    WHERE f.valid_to IS NULL
    RETURN f.id AS id, f.predicate AS predicate, f.value AS value,
           f.valid_from AS valid_from, f.valid_to AS valid_to
    ORDER BY f.predicate, f.valid_from
    """
    return _run(q, rid=resident_id)


def facts_as_of(resident_id: int, date_iso: str, label_prefix: str = "") -> list[dict]:
    q = f"""
    MATCH (r:{label_prefix}Resident {{resident_id: $rid}})-[:HAS_FACT]->(f:{label_prefix}Fact)
    WHERE f.valid_from <= $d AND (f.valid_to IS NULL OR f.valid_to > $d)
    RETURN f.id AS id, f.predicate AS predicate, f.value AS value,
           f.valid_from AS valid_from, f.valid_to AS valid_to
    ORDER BY f.predicate, f.valid_from
    """
    return _run(q, rid=resident_id, d=date_iso)


def full_history(resident_id: int, label_prefix: str = "") -> list[dict]:
    q = f"""
    MATCH (r:{label_prefix}Resident {{resident_id: $rid}})-[:HAS_FACT]->(f:{label_prefix}Fact)
    RETURN f.id AS id, f.predicate AS predicate, f.value AS value,
           f.valid_from AS valid_from, f.valid_to AS valid_to
    ORDER BY f.predicate, f.valid_from
    """
    return _run(q, rid=resident_id)


def history_rows(resident_id: int, label_prefix: str = "") -> list[dict]:
    """Every fact with the item it is about (through ABOUT), if it has one."""
    q = f"""
    MATCH (r:{label_prefix}Resident {{resident_id: $rid}})-[:HAS_FACT]->(f:{label_prefix}Fact)
    OPTIONAL MATCH (f)-[:ABOUT]->(i:{label_prefix}Item)
    OPTIONAL MATCH (h:{label_prefix}Hub)-[:HAS_ITEM]->(i)
    RETURN f.id AS id, f.predicate AS predicate, f.value AS value,
           f.frequency AS frequency, f.valid_from AS valid_from, f.valid_to AS valid_to,
           f.subject_key AS subject_key,
           i.key AS item_key, i.name AS item_name, h.type AS hub
    """
    return _run(q, rid=resident_id)


def group_history(rows: list[dict]) -> list[dict]:
    """
    Group facts by item (hub + item key). Facts with no item fall back to
    their predicate and value, so nothing is hidden.
    Each group: hub, key, name, facts (oldest first), current (valid_to is null).
    """
    groups: dict[tuple, dict] = {}
    for r in rows:
        if r.get("id") is None:
            continue
        hub = r.get("hub") or r.get("predicate")
        key = r.get("item_key") or r.get("subject_key") or (r.get("value") or "").strip().lower()
        name = r.get("item_name") or r.get("subject_key") or r.get("value")

        group = groups.setdefault((hub, key), {"hub": hub, "key": key, "name": name, "facts": []})
        group["facts"].append({
            "id": r["id"],
            "value": r.get("value"),
            "frequency": r.get("frequency"),
            "valid_from": r.get("valid_from"),
            "valid_to": r.get("valid_to"),
        })

    out = []
    for group in groups.values():
        group["facts"].sort(key=lambda f: f["valid_from"] or "")
        group["current"] = [f for f in group["facts"] if f["valid_to"] is None]
        out.append(group)
    return sorted(out, key=lambda g: (g["hub"] or "", g["name"] or ""))