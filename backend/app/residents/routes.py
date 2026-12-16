from fastapi import APIRouter, Depends
from app.auth.deps import get_db, require_permission
from .models import Resident
from .schemas import ResidentIn, ResidentOut

router = APIRouter(prefix="/residents", tags=["residents"])


@router.post("", response_model=ResidentOut, status_code=201)
def create_resident(
    data: ResidentIn,
    user=Depends(require_permission("create_resident")),
    db=Depends(get_db),
):
    resident = Resident(**data.model_dump(), created_by=user.id)
    db.add(resident)
    db.commit()
    db.refresh(resident)
    return resident


@router.get("", response_model=list[ResidentOut])
def list_residents(
    user=Depends(require_permission("view_residents")),
    db=Depends(get_db),
):
    return db.query(Resident).order_by(Resident.id.desc()).all()