# app/careplan/routes.py
"""Skill files: list, sync from files, read one version, approve. Generation is in generate_routes.py."""
from fastapi import APIRouter, Depends, HTTPException

from app.auth.deps import get_db, require_permission
from app.careplan import service
from app.careplan.models import SkillVersion

router = APIRouter(prefix="/careplan/skills", tags=["care plan skills"])


@router.post("/sync")
def sync(user=Depends(require_permission("manage_skills")), db=Depends(get_db)):
    """Read the template files. Changed files become new drafts."""
    return service.sync_from_files(db)


@router.get("")
def list_versions(user=Depends(require_permission("view_care_plan")), db=Depends(get_db)):
    rows = db.query(SkillVersion).order_by(SkillVersion.category, SkillVersion.id.desc()).all()
    return [
        {
            "id": r.id,
            "category": r.category,
            "version_label": r.version_label,
            "status": r.status,
            "validation_errors": r.validation_errors,
            "content_hash": r.content_hash[:12],
            "approved_by": r.approved_by,
            "approved_at": r.approved_at,
        }
        for r in rows
    ]


@router.get("/{version_id}")
def get_version(version_id: int, user=Depends(require_permission("view_care_plan")),
                db=Depends(get_db)):
    """Full content of one skill version, so the reviewer can read it before approving."""
    row = db.get(SkillVersion, version_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skill version not found")
    return {
        "id": row.id,
        "category": row.category,
        "version_label": row.version_label,
        "status": row.status,
        "content": row.content,
        "content_hash": row.content_hash,
        "validation_errors": row.validation_errors,
        "approved_by": row.approved_by,
        "approved_at": row.approved_at,
    }


@router.post("/{version_id}/approve")
def approve(version_id: int, user=Depends(require_permission("manage_skills")),
            db=Depends(get_db)):
    try:
        row = service.approve(db, version_id, user)
    except service.SkillError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    return {"id": row.id, "category": row.category, "status": row.status}