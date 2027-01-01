from dotenv import load_dotenv
load_dotenv()

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth.models import Base, engine
from app.auth.routes import router as auth_router
from app.residents import models as residents_models  # noqa: registers the table
from app.residents.routes import router as residents_router
from app.documents import models as documents_models  # noqa: registers the table
from app.documents.routes import router as documents_router
from app.ontology import models as ontology_models  # noqa: registers the table
from app.ontology.startup import register_active_version
from app.ontology.routes import router as ontology_router
from app.extraction import models as extraction_models  # noqa: registers the tables
from app.extraction.routes import router as extraction_router
from app.review import models as review_models  # noqa: registers the table
from app.review.routes import router as review_router
from app.graph.client import close_driver, init_driver
from app.graph.routes import router as graph_router
from app.residents.intake_routes import router as intake_router
from app.db_migrate import add_missing_columns
from app.careplan import models as careplan_models  # noqa: registers the tables
from app.careplan.routes import router as skills_router
from app.careplan.generate_routes import router as careplan_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_driver()
    except Exception as e:
        # The app still starts if Neo4j is down. Approvals will be retried later.
        print(f"Neo4j not available at startup: {e}")
    yield
    close_driver()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "https://elder-care-beta.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database setup: create missing tables, then add missing columns to existing tables
Base.metadata.create_all(bind=engine)
added = add_missing_columns()
if added:
    print("DB migration added:", added)

# Stops startup with a clear error if the active ontology file is missing or invalid
register_active_version()

app.include_router(auth_router)
app.include_router(residents_router)
app.include_router(documents_router)
app.include_router(ontology_router)
app.include_router(extraction_router)
app.include_router(review_router)
app.include_router(graph_router)
app.include_router(intake_router)
app.include_router(skills_router)     # /careplan/skills (app/careplan/routes.py)
app.include_router(careplan_router)   # /careplan (app/careplan/generate_routes.py)