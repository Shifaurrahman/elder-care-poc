from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, UniqueConstraint
from app.auth.models import Base


class OntologyVersion(Base):
    __tablename__ = "ontology_versions"

    id = Column(Integer, primary_key=True)
    version = Column(String, unique=True, nullable=False)
    file_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    activated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ActiveOntology(Base):
    """Single row (id = 1) holding the version the app uses."""
    __tablename__ = "active_ontology"

    id = Column(Integer, primary_key=True)
    version = Column(String, nullable=False)
    activated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    activated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class OntologyAmendment(Base):
    __tablename__ = "ontology_amendments"

    id = Column(Integer, primary_key=True)
    status = Column(String, nullable=False)           # pending | approved | rejected
    suggested_type = Column(String, nullable=False)   # group key from extraction
    entity_name = Column(String, nullable=False)
    relationship_name = Column(String, nullable=False)
    change_json = Column(Text, nullable=False)
    reason = Column(Text, nullable=False)
    new_version = Column(String, nullable=True)
    proposed_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    proposed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime, nullable=True)


class AmendmentEvidence(Base):
    __tablename__ = "amendment_evidence"
    __table_args__ = (
        UniqueConstraint("amendment_id", "candidate_id", name="uq_amendment_candidate"),
    )

    id = Column(Integer, primary_key=True)
    amendment_id = Column(Integer, ForeignKey("ontology_amendments.id"), nullable=False)
    candidate_id = Column(Integer, ForeignKey("fact_candidates.id"), nullable=False)