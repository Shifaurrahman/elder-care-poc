from fastapi import APIRouter, Depends
from app.auth.deps import get_current_user
from .registry import load_active_ontology, active_version

router = APIRouter(prefix="/ontology", tags=["ontology"])


@router.get("/active")
def get_active_ontology(user=Depends(get_current_user)):
    onto = load_active_ontology()
    return {
        "version": active_version(),
        "name": onto["ontology"]["name"],
        "status": onto["ontology"].get("status", "unknown"),
        "entityTypes": list(onto["entityTypes"].keys()),
    }