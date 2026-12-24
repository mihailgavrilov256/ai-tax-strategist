from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ARTICLE_RE = re.compile(r"^статья\s+(\d+(?:\.\d+)*)[.\s]?\s*(.*)$", re.IGNORECASE)
PART_RE = re.compile(r"^(\d{1,3})\s*\.\s+")
PAGE_NUM_RE = re.compile(r"\s*стр\.?\s*\d{1,4}\s*$", re.IGNORECASE)
CHAPTER_RE = re.compile(r"^(часть|раздел|глава|параграф)\s+\S.*$", re.IGNORECASE)


def read_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".docx":
        return _read_docx(path)
    if ext in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="ignore")
    if ext in (".html", ".htm"):
        raw = path.read_text(encoding="utf-8", errors="ignore")
        raw = re.sub(r"<!--[\s\S]*?-->", " ", raw)
        raw = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", raw, flags=re.IGNORECASE)
        raw = re.sub(r"<(?:br|/p|/div|/tr|/td|/h[1-6]|/li|/table|p|div|h[1-6]|li|tr|table)[^>]*>", "\n", raw, flags=re.IGNORECASE)
        raw = re.sub(r"<[^>]+>", " ", raw)
        return html.unescape(raw)
    if ext == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    raise ValueError(f"Неизвестный формат файла: {ext}")


def _read_docx(path: Path) -> str:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = Document(str(path))
    lines: list[str] = []
    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            lines.append(Paragraph(child, document).text)
        elif child.tag.endswith("}tbl"):
            for row in Table(child, document).rows:
                for cell in row.cells:
                    lines.append(cell.text)
    return "\n".join(lines)


def normalize(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    lines: list[str] = []
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        line = PAGE_NUM_RE.sub("", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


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


def parse(text: str, max_chunk: int, jurisdiction: str) -> list[dict]:
    lines = text.splitlines()
    chunks: list[dict] = []
    chapter: str | None = None
    article: str | None = None
    part: str | None = None
    title: str | None = None
    buffer: list[str] = []
    seq = 0

    def flush() -> None:
        nonlocal seq
        content = " ".join(buffer).strip()
        if not content:
            return
        slug = (article or "doc").replace("ст. ", "st").replace(".", "-")
        for piece in split_long(content, max_chunk):
            seq += 1
            chunks.append(
                {
                    "id": f"{slug}-{seq:04d}",
                    "jurisdiction": jurisdiction,
                    "article": article,
                    "chapter": chapter,
                    "part": part,
                    "title": title,
                    "text": piece,
                }
            )
        buffer.clear()

    for line in lines:
        article_match = ARTICLE_RE.match(line)
        if article_match and len(line) < 160:
            flush()
            article = f"ст. {article_match.group(1)}"
            part = None
            title = article_match.group(2).strip() or None
            continue
        if CHAPTER_RE.match(line) and len(line) < 120:
            flush()
            chapter = line.strip()
            continue
        part_match = PART_RE.match(line)
        if part_match and article is not None:
            flush()
            part = f"п. {part_match.group(1)}"
            buffer.append(line)
            continue
        buffer.append(line)

    flush()
    return chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Парсинг налогового кодекса в чанки JSON для корпуса")
    parser.add_argument("input", type=Path, help="путь к .docx/.txt/.html/.pdf")
    parser.add_argument("--out", type=Path, default=Path("app/data/tax_code_chunks.json"))
    parser.add_argument("--max-chunk", type=int, default=1500)
    parser.add_argument("--jurisdiction", default="РФ", help="метка юрисдикции для чанков (РФ, РК, …)")
    parser.add_argument(
        "--merge",
        action="store_true",
        help="дополнить существующий корпус (чанки той же юрисдикции заменяются)",
    )
    args = parser.parse_args()

    text = normalize(read_text(args.input))
    new_chunks = parse(text, args.max_chunk, args.jurisdiction)

    existing = None
    if args.merge and args.out.exists():
        try:
            existing = json.loads(args.out.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            existing = None

    old_chunks: list[dict] = []
    sources: list[str] = []
    if existing:
        old_chunks = [
            chunk for chunk in existing.get("chunks", []) if chunk.get("jurisdiction") != args.jurisdiction
        ]
        old_chunks = [{**chunk, "jurisdiction": chunk.get("jurisdiction") or "РФ"} for chunk in old_chunks]
        sources = existing.get("sources", [])

    entry = f"{args.jurisdiction}: {args.input}"
    if entry not in sources:
        sources.append(entry)

    chunks = old_chunks + new_chunks
    payload = {
        "generated_at": date.today().isoformat(),
        "sources": sources,
        "chunks": chunks,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    per_jur = {}
    for chunk in chunks:
        per_jur[chunk["jurisdiction"]] = per_jur.get(chunk["jurisdiction"], 0) + 1
    print(f"OK: всего {len(chunks)} чанков: " + ", ".join(f"{k} — {v}" for k, v in sorted(per_jur.items())))
    print(f"Записано: {args.out}")


if __name__ == "__main__":
    main()
