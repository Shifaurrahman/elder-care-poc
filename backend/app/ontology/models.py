from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime
from app.auth.models import Base


class OntologyVersion(Base):
    __tablename__ = "ontology_versions"

    id = Column(Integer, primary_key=True)
    version = Column(String, unique=True, nullable=False)
    file_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    activated_at = Column(DateTime, default=datetime.utcnow, nullable=False)