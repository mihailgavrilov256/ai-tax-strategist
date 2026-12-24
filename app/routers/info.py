from fastapi import APIRouter

from app.config import settings
from app.schemas import HealthResponse, InfoResponse
from app.services.retrieval import get_retriever

router = APIRouter(tags=["Служебное"])


@router.get("/info", response_model=InfoResponse, summary="Описание сервиса и используемой модели")
def get_info() -> InfoResponse:
    return InfoResponse(
        name=settings.app_name,
        version=settings.app_version,
        description=settings.app_description,
        model="bm25-retriever-v1 (корпус: налоговые кодексы, постатейные чанки)",
        endpoints=["GET /info", "GET /health", "POST /forward"],
    )


@router.get("/health", response_model=HealthResponse, summary="Проверка готовности")
def health() -> HealthResponse:
    return HealthResponse(corpus_chunks=len(get_retriever().chunks))
