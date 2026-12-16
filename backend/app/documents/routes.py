import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from app.auth.deps import get_db, require_permission
from app.residents.models import Resident
from .models import Document
from .schemas import DocumentOut
from .extract import extract_text

router = APIRouter(prefix="/residents/{resident_id}/documents", tags=["documents"])

BACKEND_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = BACKEND_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_TYPES = {"pdf", "docx", "txt"}
MAX_BYTES = 10 * 1024 * 1024  # 10 MB


def get_resident_or_404(resident_id: int, db):
    resident = db.query(Resident).filter(Resident.id == resident_id).first()
    if not resident:
        raise HTTPException(status_code=404, detail="Resident not found")
    return resident


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    resident_id: int,
    file: UploadFile = File(...),
    user=Depends(require_permission("upload_file")),
    db=Depends(get_db),
):
    get_resident_or_404(resident_id, db)

    filename = file.filename or "unnamed"
    file_type = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if file_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=422,
            detail="Only .pdf, .docx and .txt files are allowed",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="File is empty")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 10 MB")

    # Read the text first. If the file is broken, nothing is saved.
    try:
        text = extract_text(file_type, data)
    except Exception:
        raise HTTPException(
            status_code=422,
            detail="Could not read text from this file",
        )

    stored_name = f"{uuid.uuid4().hex}.{file_type}"
    file_path = UPLOAD_DIR / stored_name
    file_path.write_bytes(data)

    doc = Document(
        resident_id=resident_id,
        filename=filename,
        file_type=file_type,
        storage_path=f"uploads/{stored_name}",
        extracted_text=text,
        uploaded_by=user.id,
    )

    try:
        db.add(doc)
        db.commit()
        db.refresh(doc)
    except Exception:
        # Database failed: remove the saved file so no orphan is left behind
        db.rollback()
        file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="Could not save the document")

    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(
    resident_id: int,
    user=Depends(require_permission("view_residents")),
    db=Depends(get_db),
):
    get_resident_or_404(resident_id, db)
    return (
        db.query(Document)
        .filter(Document.resident_id == resident_id)
        .order_by(Document.uploaded_at.desc())
        .all()
    )