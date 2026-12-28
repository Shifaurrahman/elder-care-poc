from datetime import datetime

from app.extraction.models import FactCandidate
from app.review.models import ReviewLog
from app.review.service import write_graph_for


def backfill_graph(db, user_id: int, label_prefix: str = "") -> dict:
    """
    Rewrite every approved and written fact to the graph.
    - approved facts that succeed become written.
    - written facts are refreshed: their hub, item and ABOUT links are rebuilt.
    - a failure is recorded with its reason and does not stop the rest.
    """
    candidates = (
        db.query(FactCandidate)
        .filter(FactCandidate.status.in_(("approved", "written")))
        .order_by(FactCandidate.id)
        .all()
    )

    summary = {"checked": len(candidates), "newly_written": 0, "refreshed": 0, "failed": []}

    for c in candidates:
        was = c.status
        try:
            write_graph_for(db, c, label_prefix=label_prefix)
            if was == "approved":
                c.status = "written"
                db.add(ReviewLog(
                    candidate_id=c.id,
                    action="graph_write",
                    old_status="approved",
                    new_status="written",
                    decided_by=user_id,
                    decided_at=datetime.utcnow(),
                ))
                summary["newly_written"] += 1
            else:
                summary["refreshed"] += 1
            db.commit()
        except Exception as e:
            db.rollback()
            summary["failed"].append({
                "id": c.id,
                "entity_type": c.entity_type,
                "status": was,
                "reason": str(e),
            })

    return summary