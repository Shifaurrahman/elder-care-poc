from dotenv import load_dotenv
load_dotenv()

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

Base.metadata.create_all(bind=engine)

# Stops startup with a clear error if the active ontology file is missing or invalid
register_active_version()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "https://elder-care-beta.vercel.app/",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(residents_router)
app.include_router(documents_router)
app.include_router(ontology_router)
app.include_router(extraction_router)
app.include_router(review_router)