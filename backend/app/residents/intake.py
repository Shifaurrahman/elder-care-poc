from datetime import date

from pydantic import BaseModel, field_validator

from app.documents.models import Document
from app.extraction.models import ExtractionRun
from app.extraction.pipeline import run_extraction
from app.residents.models import Resident

INTAKE_KIND = "intake"
NOTES_MAX = 5000


class IntakeError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class IntakeIn(BaseModel):
    full_name: str
    date_of_birth: date
    room: str | None = None
    medical_notes: str | None = None

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("Full name is required")
        if len(v) > 120:
            raise ValueError("Full name is too long (max 120 characters)")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("Date of birth cannot be in the future")
        return v

    @field_validator("room", "medical_notes", mode="before")
    @classmethod
    def _optional(cls, v):
        if isinstance(v, str):
            v = v.strip()
        return v or None

    @field_validator("medical_notes")
    @classmethod
    def _notes_len(cls, v):
        if v and len(v) > NOTES_MAX:
            raise ValueError(f"Medical notes are too long (max {NOTES_MAX} characters)")
        return v


def _find_intake_doc(db, resident_id: int):
    return db.query(Document).filter_by(resident_id=resident_id, source_kind=INTAKE_KIND).first()


def _intake_document(db, resident_id: int, user_id: int, notes: str) -> Document:
    """The typed notes as a source record. There is no file behind it."""
    doc = _find_intake_doc(db, resident_id)
    if doc is None:
        doc = Document(
            resident_id=resident_id,
            filename="Intake notes (typed)",
            file_type="text",
            storage_path=f"intake:{resident_id}",
            extracted_text=notes,
            uploaded_by=user_id,
            source_kind=INTAKE_KIND,
        )
        db.add(doc)
    elif doc.extracted_text != notes:
        doc.extracted_text = notes
    db.commit()
    return doc


def _run_intake(db, res: Resident, user, notes: str, call_model, model, onto) -> dict:
    doc = _intake_document(db, res.id, user.id, notes)
    run = run_extraction(db, doc, call_model, model, onto, requested_by=user.id)
    return {
        "run_id": run.id,
        "status": run.status,
        "error": run.error,
        "candidates_found": run.candidates_found,
        "skipped_duplicates": run.skipped_duplicates,
    }


def _safe_run(db, res: Resident, user, notes: str, call_model, model, onto) -> dict:
    """An unexpected error becomes a failed run. The resident and notes are already saved."""
    try:
        return _run_intake(db, res, user, notes, call_model, model, onto)
    except Exception as e:
        db.rollback()
        return {"run_id": None, "status": "failed", "error": str(e),
                "candidates_found": 0, "skipped_duplicates": 0}


def create_resident_with_intake(db, user, data: IntakeIn, call_model, model, onto) -> dict:
    res = Resident(
        full_name=data.full_name,
        date_of_birth=data.date_of_birth,
        room=data.room,
        created_by=user.id,
    )
    db.add(res)
    db.commit()

    extraction = None
    if data.medical_notes:
        extraction = _safe_run(db, res, user, data.medical_notes, call_model, model, onto)
    return {"resident_id": res.id, "full_name": res.full_name, "extraction": extraction}


def retry_intake_extraction(db, resident_id: int, user, call_model, model, onto) -> dict:
    res = db.get(Resident, resident_id)
    if res is None:
        raise IntakeError(404, "Resident not found")
    doc = _find_intake_doc(db, resident_id)
    if doc is None or not doc.extracted_text:
        raise IntakeError(422, "No medical notes are saved for this resident")
    return _safe_run(db, res, user, doc.extracted_text, call_model, model, onto)


def intake_summary(db, resident_id: int) -> dict:
    if db.get(Resident, resident_id) is None:
        raise IntakeError(404, "Resident not found")
    doc = _find_intake_doc(db, resident_id)
    if doc is None:
        return {"notes": None, "last_run": None}
    run = (db.query(ExtractionRun)
           .filter_by(document_id=doc.id)
           .order_by(ExtractionRun.id.desc())
           .first())
    last = None if run is None else {
        "run_id": run.id,
        "status": run.status,
        "error": run.error,
        "candidates_found": run.candidates_found,
        "skipped_duplicates": run.skipped_duplicates,
    }
    return {"notes": doc.extracted_text, "last_run": last}