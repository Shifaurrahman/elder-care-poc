from fastapi import APIRouter, Depends, HTTPException

from app.auth.deps import get_current_user, get_db, require_permission
from app.graph.backfill import backfill_graph
from app.graph.client import get_driver, ping
#from app.graph.queries import current_facts, facts_as_of, full_history
from app.residents.models import Resident
from app.graph.queries import (
    current_facts, facts_as_of, full_history, group_history, history_rows,
)

router = APIRouter(tags=["graph"])


@router.get("/graph/status")
def graph_status(user=Depends(get_current_user)):
    return {"neo4j_connected": ping()}


@router.post("/graph/backfill")
def graph_backfill(user=Depends(require_permission("rebuild_graph")), db=Depends(get_db)):
    """Manager only. Rebuild the graph from all approved and written facts."""
    try:
        return backfill_graph(db, user.id)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Backfill failed: {e}")


def _resident_or_404(db, resident_id: int):
    if db.get(Resident, resident_id) is None:
        raise HTTPException(status_code=404, detail="Resident not found")


@router.get("/residents/{resident_id}/graph/current")
def graph_current(resident_id: int, user=Depends(require_permission("view_residents")),
                  db=Depends(get_db)):
    _resident_or_404(db, resident_id)
    try:
        return current_facts(resident_id)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Knowledge graph unavailable: {e}")


@router.get("/residents/{resident_id}/graph/history")
def graph_history(resident_id: int, user=Depends(require_permission("view_residents")),
                  db=Depends(get_db)):
    _resident_or_404(db, resident_id)
    try:
        return full_history(resident_id)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Knowledge graph unavailable: {e}")


@router.get("/residents/{resident_id}/graph/history-by-item")
def graph_history_by_item(resident_id: int, user=Depends(require_permission("view_residents")),
                          db=Depends(get_db)):
    """History grouped by item (for example Amlodipine: 5 mg, then 10 mg)."""
    _resident_or_404(db, resident_id)
    try:
        return group_history(history_rows(resident_id))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Knowledge graph unavailable: {e}")


@router.get("/residents/{resident_id}/graph/as-of")
def graph_as_of(resident_id: int, date: str, user=Depends(require_permission("view_residents")),
                db=Depends(get_db)):
    _resident_or_404(db, resident_id)
    try:
        return facts_as_of(resident_id, date)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Knowledge graph unavailable: {e}")


@router.get("/residents/{resident_id}/graph/item")
def graph_item(resident_id: int, hub: str, key: str,
               user=Depends(require_permission("view_residents")), db=Depends(get_db)):
    """
    Details for one item node: its current value(s) and its full history,
    with the source document of each fact.
    """
    _resident_or_404(db, resident_id)
    q = """
    MATCH (r:Resident {resident_id: $rid})-[:HAS_HUB]->(:Hub {type: $hub})
          -[:HAS_ITEM]->(i:Item {key: $key})
    OPTIONAL MATCH (i)<-[:ABOUT]-(f:Fact)
    OPTIONAL MATCH (f)-[:FROM]->(d:Document)
    RETURN i.name AS name, f.id AS id, f.predicate AS predicate, f.value AS value,
           f.valid_from AS valid_from, f.valid_to AS valid_to, d.document_id AS document_id
    ORDER BY f.valid_from
    """
    try:
        with get_driver().session() as s:
            rows = [dict(r) for r in s.run(q, rid=resident_id, hub=hub, key=key)]
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Knowledge graph unavailable: {e}")

    if not rows or rows[0]["name"] is None:
        raise HTTPException(status_code=404, detail="Item not found in the graph")

    facts = [
        {
            "id": r["id"],
            "predicate": r["predicate"],
            "value": r["value"],
            "valid_from": r["valid_from"],
            "valid_to": r["valid_to"],
            "document_id": r["document_id"],
        }
        for r in rows if r["id"] is not None
    ]
    return {
        "name": rows[0]["name"],
        "hub": hub,
        "current": [f for f in facts if f["valid_to"] is None],
        "history": facts,
    }


@router.get("/residents/{resident_id}/graph/network")
def graph_network(resident_id: int, user=Depends(require_permission("view_residents")),
                  db=Depends(get_db)):
    """Resident -> Hub -> Item. Item label shows the current dose if one is linked."""
    _resident_or_404(db, resident_id)

    q = """
    MATCH (r:Resident {resident_id: $rid})-[:HAS_HUB]->(h:Hub)
    OPTIONAL MATCH (h)-[:HAS_ITEM]->(i:Item)
    OPTIONAL MATCH (i)<-[:ABOUT]-(f:Fact {predicate: 'hasPrescription'})
      WHERE f.valid_to IS NULL
    RETURN r, h, i, collect(f.value) AS doses
    """
    nodes, edges = {}, {}

    def put_node(n, kind, label, **extra):
        key = f"{kind}:{n.element_id}"
        nodes.setdefault(key, {"id": key, "kind": kind, "label": label, **extra})
        return key

    def put_edge(source, target, label):
        key = f"{source}-{target}-{label}"
        edges.setdefault(key, {"id": key, "source": source, "target": target, "label": label})

    try:
        with get_driver().session() as s:
            for rec in s.run(q, rid=resident_id):
                r = rec["r"]
                rkey = put_node(r, "Resident", r.get("name") or f"Resident {resident_id}")

                h = rec["h"]
                hub_type = h.get("type") or h.get("name", "Hub")
                hkey = put_node(h, "Hub", hub_type)
                put_edge(rkey, hkey, "HAS_HUB")

                i = rec["i"]
                if i is None:
                    continue
                label = i.get("name", "")
                doses = [d for d in rec["doses"] if d]
                if doses:
                    label = f"{label} · {', '.join(doses)}"
                ikey = put_node(i, "Item", label, hub=hub_type, key=i.get("key"))
                put_edge(hkey, ikey, "HAS_ITEM")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Knowledge graph unavailable: {e}")

    return {"nodes": list(nodes.values()), "edges": list(edges.values())}