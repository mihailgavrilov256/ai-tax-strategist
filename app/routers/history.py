from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import QueryHistory
from app.schemas import DeleteHistoryResponse, HistoryItem, HistoryPage

router = APIRouter(tags=["История запросов (JWT)"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[str, Depends(get_current_user)]


@router.get("/history", response_model=HistoryPage, summary="История запросов: фильтр + пагинация")
def list_history(
    db: DbSession,
    _: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str | None, Query(description="Фильтр: подстрока в тексте запроса")] = None,
) -> HistoryPage:
    stmt = select(QueryHistory)
    if q:
        stmt = stmt.where(QueryHistory.query.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(QueryHistory.id.desc()).limit(limit).offset(offset)).all()
    return HistoryPage(
        items=[HistoryItem.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.delete("/history", response_model=DeleteHistoryResponse, summary="Удалить всю историю (только по JWT)")
def delete_history(db: DbSession, _: CurrentUser) -> DeleteHistoryResponse:
    deleted = db.execute(delete(QueryHistory)).rowcount or 0
    db.commit()
    return DeleteHistoryResponse(deleted=deleted)
