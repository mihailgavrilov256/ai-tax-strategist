from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Tax Strategist"
    app_version: str = "0.1.0"
    app_description: str = (
        "RAG-сервис налогового консультирования: по запросу находит положения "
        "налоговых кодексов (НК РФ, НК Казахстана, НК Грузии) и возвращает ответ "
        "с точными цитатами (статья, пункт, текст). Не является юридической консультацией."
    )

    corpus_path: Path = BASE_DIR / "app" / "data" / "tax_code_chunks.json"
    db_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'tax_strategist.db').as_posix()}"

    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    admin_username: str = "admin"
    admin_password: str = "change-me"

    default_top_k: int = 3

    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-chat"
    llm_timeout_seconds: int = 30
    llm_max_citations: int = 8
    llm_expand_query: bool = False


settings = Settings()
