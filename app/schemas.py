from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MODEL_NAME = "bm25-retriever-v1"


class ForwardRequest(BaseModel):

    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        examples=["Доходы, не подлежащие налогообложению"],
        description="Вопрос или описание налоговой ситуации",
    )
    top_k: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Сколько релевантных положений НК РФ вернуть (от 1 до 10)",
    )
    jurisdiction: Literal["РФ", "РК", "Грузия"] | None = Field(
        None,
        examples=["РФ"],
        description="Искать только в этой юрисдикции (РФ / РК / Грузия); null — во всех кодексах",
    )


class Citation(BaseModel):

    article: str = Field(..., description="Статья кодекса, например «ст. 217»")
    jurisdiction: str | None = Field(None, description="Юрисдикция корпуса (РФ, РК, …)")
    chapter: str | None = Field(None, description="Глава кодекса")
    part: str | None = Field(None, description="Пункт (абзац) статьи")
    title: str | None = Field(None, description="Название статьи кодекса")
    source_type: str | None = Field(
        None, description="Тип источника: null — статья кодекса, fns_qa — разъяснение ФНС"
    )
    source_url: str | None = Field(None, description="Ссылка на источник (для разъяснений ФНС)")
    quote: str = Field(..., description="Точная цитата из текста статьи")
    score: float = Field(..., description="Релевантность по BM25 (чем больше, тем лучше)")


class ForwardResponse(BaseModel):

    query: str
    model: str = Field(..., description="Версия используемого ретривера")
    total_found: int = Field(..., description="Сколько цитат вернули")
    citations: list[Citation]
    answer: str | None = Field(
        None,
        description=(
            "Ответ языковой модели, построенный только на цитатах; "
            "null, если LLM не настроен или недоступен"
        ),
    )


class InfoResponse(BaseModel):

    name: str
    version: str
    description: str
    model: str
    endpoints: list[str]


class HealthResponse(BaseModel):

    status: str = "ok"
    corpus_chunks: int = Field(..., description="Число чанков корпуса НК РФ в памяти")


class LoginRequest(BaseModel):

    username: str = Field(..., min_length=1, examples=["admin"])
    password: str = Field(..., min_length=1)


class TokenResponse(BaseModel):

    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Срок действия токена в секундах")
    username: str


class HistoryItem(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    query: str
    top_k: int
    model: str
    results_count: int
    created_at: datetime


class HistoryPage(BaseModel):

    items: list[HistoryItem]
    total: int = Field(..., description="Всего записей после фильтра")
    limit: int
    offset: int


class DeleteHistoryResponse(BaseModel):

    deleted: int
