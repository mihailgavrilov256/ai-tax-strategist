import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import QueryHistory

TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=test_engine)


def override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

settings.llm_api_key = ""
settings.llm_expand_query = False


@pytest.fixture(autouse=True)
def clean_history():
    with TestSession() as db:
        db.execute(delete(QueryHistory))
        db.commit()
    yield


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_info_returns_service_description(client):
    response = client.get("/info")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == settings.app_name
    assert body["description"]
    assert "POST /forward" in body["endpoints"]


def test_forward_returns_citations(client):
    response = client.post(
        "/forward",
        json={"query": "Какие доходы не подлежат налогообложению", "top_k": 3},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["query"]
    assert body["model"]
    assert body["total_found"] >= 1
    assert "answer" in body
    assert len(body["citations"]) == body["total_found"]
    for citation in body["citations"]:
        assert citation["article"].startswith("ст.")
        assert citation["quote"]
        assert citation["score"] > 0


@pytest.mark.parametrize(
    "payload",
    [
        {"query": "", "top_k": 3},
        {"top_k": 3},
        {"query": "налог", "top_k": 0},
        {"query": "налог", "top_k": 11},
        {"query": "налог", "jurisdiction": "Марс"},
    ],
)
def test_forward_validation_errors_422(client, payload):
    assert client.post("/forward", json=payload).status_code == 422


def test_history_without_token_401(client):
    assert client.get("/history").status_code == 401
