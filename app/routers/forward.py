from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import QueryHistory
from app.schemas import MODEL_NAME, Citation, ForwardRequest, ForwardResponse
from app.services.generator import expand_query_with_llm, generate_answer
from app.services.retrieval import enrich_with_article_heads, search_corpus_multi

router = APIRouter(tags=["Основной сценарий"])


@router.post(
    "/forward",
    response_model=ForwardResponse,
    summary="Запрос → поиск по корпусу НК РФ → ответ с цитатами",
)
def forward(request: ForwardRequest, db: Annotated[Session, Depends(get_db)]) -> ForwardResponse:
    variants = [request.query]
    if settings.llm_expand_query:
        variants.extend(expand_query_with_llm(request.query))
    citations = search_corpus_multi(variants, request.top_k, request.jurisdiction)
    answer = (
        generate_answer(
            request.query,
            enrich_with_article_heads(citations[: settings.llm_max_citations]),
        )
        if citations
        else None
    )
    db.add(
        QueryHistory(
            query=request.query,
            top_k=request.top_k,
            model=MODEL_NAME,
            results_count=len(citations),
        )
    )
    db.commit()
    return ForwardResponse(
        query=request.query,
        model=MODEL_NAME,
        total_found=len(citations),
        citations=[Citation(**citation) for citation in citations],
        answer=answer,
    )
