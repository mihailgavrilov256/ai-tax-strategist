from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import Base, engine
from app.routers import auth, forward, history, info
from app.services.retrieval import get_retriever


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    get_retriever()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        settings.app_description
        + " Интерактивная документация со схемами — на /docs (Swagger UI)."
    ),
    lifespan=lifespan,
)

app.include_router(info.router)
app.include_router(auth.router)
app.include_router(forward.router)
app.include_router(history.router)

app.mount(
    "/ui",
    StaticFiles(directory=Path(__file__).resolve().parent / "static", html=True),
    name="ui",
)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/ui")
