from sqlalchemy import create_engine, Column, Integer, String, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker

# timeout: wait up to 30 seconds if the database is briefly locked,
# instead of failing straight away with "database is locked"
engine = create_engine(
    "sqlite:///./care.db",
    connect_args={"check_same_thread": False, "timeout": 30},
)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)  # caregiver | nurse | manager
    active = Column(Boolean, default=True)


Base.metadata.create_all(bind=engine)