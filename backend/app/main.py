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

Base.metadata.create_all(bind=engine)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(residents_router)
app.include_router(documents_router)