import logging
import re
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger("ai_tax_strategist.generator")

SYSTEM_PROMPT = (
    "Ты — налоговый консультант, отвечающий строго по RAG: твой единственный источник — "
    "список статей, который передаётся вместе с вопросом. Правила: "
    "1) отвечай ТОЛЬКО на основе этих статей, каждый тезис сопровождай ссылкой «ст. N»; "
    "2) запрещено ссылаться на статьи, которых нет в списке, и использовать знания "
    "о других нормах; "
    "3) если в статьях есть хотя бы частичный ответ — сначала изложи его, затем отметь, "
    "чего в статьях не хватает; если ответа нет вовсе — прямо напиши: «в приведённых "
    "статьях ответа нет»; "
    "4) не выдумывай нормы, ставки и цифры. Отвечай кратко и по-русски."
)
MAX_CONTEXT_CHARS = 8000
MAX_TOKENS = 1200
ARTICLE_IN_ANSWER_RE = re.compile(r"ст\.\s*(\d+(?:\.\d+)*)")

EXPAND_SYSTEM = (
    "Ты — помощник поискового движка по налоговым кодексам. Перепиши вопрос пользователя "
    "в 2–3 короткие поисковые формулировки: разверни аббревиатуры и синонимы "
    "(например, «НДФЛ» → «налог на доходы физических лиц»). Ответь ТОЛЬКО формулировками, "
    "по одной в строке, без нумерации и пояснений."
)


def expand_query_with_llm(query: str) -> list[str]:
    if not settings.llm_api_key:
        return []
    try:
        response = httpx.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            json={
                "model": settings.llm_model,
                "temperature": 0.2,
                "max_tokens": 200,
                "messages": [
                    {"role": "system", "content": EXPAND_SYSTEM},
                    {"role": "user", "content": query},
                ],
            },
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            timeout=settings.llm_timeout_seconds,
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"].strip()
        variants = [line.strip() for line in text.splitlines() if line.strip()]
        return [v for v in variants if v.lower() != query.lower()][:2]
    except Exception as exc:
        logger.warning("расширение запроса LLM недоступно: %s", exc)
        return []


def _build_context(citations: list[dict]) -> str:
    parts: list[str] = []
    total = 0
    for citation in citations:
        head = citation["article"]
        if citation.get("part"):
            head += f", {citation['part']}"
        if citation.get("title"):
            head += f", {citation['title']}"
        piece = f"[{head}]\n{citation.get('full_text') or citation['quote']}"
        if total + len(piece) > MAX_CONTEXT_CHARS:
            break
        parts.append(piece)
        total += len(piece)
    return "\n\n".join(parts)


def _grounding_violations(answer: str, citations: list[dict]) -> list[str]:
    allowed = {citation["article"].replace("ст. ", "").strip() for citation in citations}
    mentioned = ARTICLE_IN_ANSWER_RE.findall(answer)
    return sorted({num for num in mentioned if num not in allowed})


def _call_llm(messages: list[dict]) -> str | None:
    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "temperature": 0.2,
        "max_tokens": MAX_TOKENS,
        "messages": messages,
    }
    try:
        response = httpx.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            timeout=settings.llm_timeout_seconds,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        logger.warning("LLM недоступен, отдаю только цитаты: %s", exc)
        return None


def generate_answer(query: str, citations: list[dict]) -> str | None:
    if not settings.llm_api_key or not citations:
        return None

    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Вопрос: {query}\n\n"
                "Статьи кодекса — единственный источник ответа:\n\n"
                f"{_build_context(citations)}"
            ),
        },
    ]

    answer = _call_llm(messages)
    if answer is None:
        return None

    violations = _grounding_violations(answer, citations)
    if not violations:
        return answer

    logger.warning("Модель сослалась на статьи вне цитат: %s, повторяю с напоминанием", violations)
    messages.append({"role": "assistant", "content": answer})
    messages.append(
        {
            "role": "user",
            "content": (
                "Ты сослался на статьи, которых нет в списке: "
                + ", ".join(f"ст. {num}" for num in violations)
                + ". Исправь ответ: ссылайся только на статьи из исходного списка."
            ),
        }
    )
    retried = _call_llm(messages)
    if retried is None:
        return None
    if _grounding_violations(retried, citations):
        logger.warning("Модель снова вышла за рамки цитат — отдаю только цитаты")
        return None
    return retried
