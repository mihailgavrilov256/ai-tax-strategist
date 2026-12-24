import json
from functools import lru_cache
from pathlib import Path

from app.config import settings

_BASE_DIR = Path(__file__).resolve().parent.parent


def _load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)["chunks"]


@lru_cache(maxsize=1)
def get_chunks() -> list[dict]:
    return _load(settings.corpus_path)


@lru_cache(maxsize=1)
def get_fns_chunks() -> list[dict]:
    return _load(_BASE_DIR / "data" / "fns_qa.json")


def get_all_chunks() -> list[dict]:
    return get_chunks() + get_fns_chunks()
