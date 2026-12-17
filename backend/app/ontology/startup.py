from app.auth.models import SessionLocal
from .models import OntologyVersion
from .registry import load_active_ontology, active_version, ontology_file


def register_active_version():
    """Load the active ontology and record its version. Stops startup if the file is bad."""
    ontology = load_active_ontology()
    version = active_version()

    db = SessionLocal()
    try:
        existing = db.query(OntologyVersion).filter(OntologyVersion.version == version).first()
        if existing is None:
            db.add(
                OntologyVersion(
                    version=version,
                    file_name=ontology_file(version).name,
                    status=ontology["ontology"].get("status", "unknown"),
                )
            )
            db.commit()
    finally:
        db.close()

    return ontology