import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent.parent
SRC = BASE.parent / "данные-ФНС" / "fns_kb_top.json"
OUT = BASE / "app" / "data" / "fns_qa.json"


def main() -> None:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    chunks = []
    for number, item in enumerate(data["items"], start=1):
        question = item["question"]
        answer = item["answer"]
        chunks.append(
            {
                "id": f"fns-{number:04d}",
                "type": "fns_qa",
                "jurisdiction": "РФ",
                "article": "Разъяснение ФНС",
                "chapter": None,
                "part": None,
                "title": question,
                "text": f"Вопрос: {question}\nОтвет: {answer}",
                "source_url": data["source"],
                "fetched_at": data.get("fetched_at"),
            }
        )
    payload = {
        "generated_at": data.get("fetched_at"),
        "sources": [data["source"]],
        "chunks": chunks,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: {len(chunks)} чанков разъяснений -> {OUT}")


if __name__ == "__main__":
    main()
