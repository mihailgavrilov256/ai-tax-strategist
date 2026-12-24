import json
import re
import sys
from datetime import date
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

URL = "https://www.nalog.gov.ru/rn77/service/kb/top/"
OUT_DIR = Path(__file__).resolve().parent.parent.parent / "данные-ФНС"
OUT = OUT_DIR / "fns_kb_top.json"

ROW_RE = re.compile(
    r"<tr>\s*<td[^>]*>.*?</td>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>\s*</tr>",
    re.DOTALL,
)
TAG_RE = re.compile(r"<[^>]+>")


def clean(html: str) -> str:
    html = html.replace("&nbsp;", " ").replace("\xa0", " ")
    text = TAG_RE.sub(" ", html)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def main() -> None:
    html = httpx.get(URL, timeout=30, follow_redirects=True).text
    items = []
    for question_html, answer_html in ROW_RE.findall(html):
        question = clean(question_html)
        answer = clean(answer_html)
        if not question or not answer or question == "Текст вопроса":
            continue
        items.append({"question": question, "answer": answer})

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": URL,
        "title": "Наиболее популярные вопросы, поступившие за неделю в Контакт-центр ФНС России",
        "fetched_at": date.today().isoformat(),
        "items": items,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: {len(items)} пар вопрос/ответ -> {OUT}")


if __name__ == "__main__":
    main()
