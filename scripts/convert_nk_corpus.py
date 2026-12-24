from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PART_LINE_RE = re.compile(r"^(\d{1,3})\s*\.\s+")
SUB_ITEM_RE = re.compile(r"^(\d+(?:\.\d+)*)\)\s+")
AMEND_LINE_RE = re.compile(
    r"^\(.*(?:в ред\.|введен|введён|утратил|исключен|исключён).*\)$"
    r"|^абзац.*утратил силу.*$"
    r"|^[-–—]\s*Федеральный закон.*$"
    r"|^КонсультантПлюс.*$",
    re.IGNORECASE,
)
LAW_SUFFIX_RE = re.compile(r"\s*[-–—]\s*Федеральный закон[^;]*;?\s*$", re.IGNORECASE)
MAX_CHUNK = 1500

PART_NAMES = {"part1": "НК РФ, часть первая", "part2": "НК РФ, часть вторая"}

CHAPTERS: list[tuple[str, str, str]] = [
    ("1", "2", "Глава 1. Законодательство о налогах и сборах"),
    ("12", "18", "Глава 2. Система налогов и сборов в Российской Федерации"),
    ("19", "23", "Глава 3. Налогоплательщики и плательщики сборов"),
    ("38", "43", "Глава 7. Объекты налогообложения"),
    ("44", "60", "Глава 8. Исполнение обязанности по уплате налогов, сборов, страховых взносов"),
    ("82", "105", "Глава 14. Налоговый контроль"),
    ("116", "129.4", "Глава 16. Виды налоговых правонарушений и ответственность за их совершение"),
    ("137", "142", "Глава 20. Рассмотрение жалоб и налоговых споров"),
    ("143", "178", "Глава 21. Налог на добавленную стоимость"),
    ("179", "206", "Глава 22. Акцизы"),
    ("207", "233", "Глава 23. Налог на доходы физических лиц"),
    ("246", "333", "Глава 25. Налог на прибыль организаций"),
    ("333.16", "333.42", "Глава 25.3. Государственная пошлина"),
    ("334", "346", "Глава 26. Налог на добычу полезных ископаемых"),
    (
        "346.1",
        "346.10",
        "Глава 26.1. Система налогообложения для сельскохозяйственных товаропроизводителей (единый сельскохозяйственный налог)",
    ),
    ("346.11", "346.25", "Глава 26.2. Упрощённая система налогообложения"),
    ("346.43", "346.53", "Глава 26.4. Патентная система налогообложения"),
    ("356", "363", "Глава 28. Транспортный налог"),
    ("364", "371", "Глава 29. Налог на игорный бизнес"),
    ("372", "386", "Глава 30. Налог на имущество организаций"),
    ("387", "398", "Глава 31. Земельный налог"),
    ("399", "409", "Глава 32. Налог на имущество физических лиц"),
    ("410", "418", "Глава 33. Торговый сбор"),
    ("419", "432", "Глава 34. Страховые взносы"),
]


def _num_key(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in value.split("."))


def chapter_for(num: str) -> str | None:
    key = _num_key(num)
    for first, last, name in CHAPTERS:
        if _num_key(first) <= key <= _num_key(last):
            return name
    return None


def split_long(text: str, max_len: int) -> list[str]:
    if len(text) <= max_len:
        return [text] if not re.fullmatch(r"\d+\.", text.strip()) else []
    sentences = re.split(r"(?<=[А-ЯЁа-яёA-Za-z][.!?])\s+", text)
    parts: list[str] = []
    buf = ""
    for sentence in sentences:
        if buf and len(buf) + len(sentence) + 1 > max_len:
            parts.append(buf.strip())
            buf = sentence
        else:
            buf = f"{buf} {sentence}".strip()
    if buf:
        parts.append(buf.strip())
    return [p for p in parts if p and not re.fullmatch(r"\d+\.", p)]


def clean_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        line = LAW_SUFFIX_RE.sub("", line).strip()
        if not line or AMEND_LINE_RE.match(line):
            continue
        lines.append(line)
    return lines


def convert(articles: list[dict], max_chunk: int) -> list[dict]:
    chunks: list[dict] = []
    for article in articles:
        num = article["num"]
        title = article.get("title", "").strip()
        code_part = PART_NAMES.get(article.get("part", ""), "")
        chapter = chapter_for(num) or code_part
        lines = clean_lines(article.get("text", ""))

        if not any(PART_LINE_RE.match(line) for line in lines):
            if any(SUB_ITEM_RE.match(line) for line in lines):
                seq = 0

                def flush_sub(content: str, sub_part: str | None) -> None:
                    nonlocal seq
                    content = content.strip()
                    if not content:
                        return
                    for piece in split_long(content, max_chunk):
                        seq += 1
                        chunks.append(_chunk(num, title, chapter, sub_part, piece, seq))

                buf: list[str] = []
                sub_part: str | None = None
                for line in lines:
                    match = SUB_ITEM_RE.match(line)
                    if match:
                        flush_sub(" ".join(buf), sub_part)
                        buf, sub_part = [line], f"пп. {match.group(1)}"
                    else:
                        buf.append(line)
                flush_sub(" ".join(buf), sub_part)
                continue

            content = "\n".join(lines).strip()
            if not content:
                continue
            for seq, piece in enumerate(split_long(content, max_chunk), start=1):
                chunks.append(_chunk(num, title, chapter, None, piece, seq))
            continue

        part: str | None = None
        buffer: list[str] = []
        seq = 0

        def flush() -> None:
            nonlocal seq
            content = " ".join(buffer).strip()
            if not content:
                return
            for piece in split_long(content, max_chunk):
                seq += 1
                chunks.append(_chunk(num, title, chapter, part, piece, seq))
            buffer.clear()

        for line in lines:
            match = PART_LINE_RE.match(line)
            if match:
                flush()
                part = f"п. {match.group(1)}"
                buffer.append(line)
            else:
                buffer.append(line)
        flush()

    return chunks


def _chunk(num: str, title: str, chapter: str, part: str | None, text: str, seq: int) -> dict:
    slug = num.replace(".", "-")
    return {
        "id": f"st{slug}-{seq:04d}",
        "jurisdiction": "РФ",
        "article": f"ст. {num}",
        "chapter": chapter or None,
        "part": part,
        "title": title or None,
        "text": text,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Конвертация nk_corpus.json в чанки корпуса")
    parser.add_argument("input", type=Path, help="путь к nk_corpus.json")
    parser.add_argument("--out", type=Path, default=Path("app/data/tax_code_chunks.json"))
    parser.add_argument("--max-chunk", type=int, default=MAX_CHUNK)
    args = parser.parse_args()

    articles = json.loads(args.input.read_text(encoding="utf-8"))
    chunks = convert(articles, args.max_chunk)
    mapped = sum(1 for chunk in chunks if chunk["chapter"])
    avg_len = sum(len(chunk["text"]) for chunk in chunks) / max(1, len(chunks))

    payload = {
        "generated_at": date.today().isoformat(),
        "sources": [f"РФ: {args.input} (НК РФ, части первая и вторая, КонсультантПлюс)"],
        "chunks": chunks,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"статей: {len(articles)}, чанков: {len(chunks)}, с главой: {mapped}, "
          f"средняя длина: {avg_len:.0f} симв.")
    sample = next((c for c in chunks if c["article"] == "ст. 217"), chunks[0])
    print("пример:", json.dumps(sample, ensure_ascii=False)[:400])
    print(f"Записано: {args.out}")


if __name__ == "__main__":
    main()
