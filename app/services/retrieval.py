import math
import re
from functools import lru_cache

import snowballstemmer

from app.services.corpus import get_all_chunks
from app.services.synonyms import PHRASE_EXPANSIONS, TOKEN_EXPANSIONS

_stemmer = snowballstemmer.stemmer("russian")
TOKEN_RE = re.compile(r"[а-яёa-z0-9]+")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[А-ЯЁа-яёA-Za-z][.!?…])\s+")


def tokenize(text: str) -> list[str]:
    return _stemmer.stemWords(TOKEN_RE.findall(text.lower()))


def make_quote(text: str, query_tokens: list[str], max_len: int = 300) -> str:
    sentences = [s.strip() for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
    sentences = [s for s in sentences if any(ch.isalpha() for ch in s)]
    if not sentences:
        return text[:max_len]
    query_set = set(query_tokens)
    best, best_overlap = sentences[0], -1
    for sentence in sentences:
        overlap = len(query_set & set(tokenize(sentence)))
        if overlap > best_overlap:
            best, best_overlap = sentence, overlap
    if len(best) > max_len:
        return best[:max_len].rstrip() + "…"
    return best


def expand_query(query: str, query_tokens: list[str]) -> list[str]:
    expanded = list(query_tokens)
    query_lower = query.lower()
    for phrase, meaning in PHRASE_EXPANSIONS.items():
        if phrase in query_lower:
            expanded.extend(tokenize(meaning))
    for token in set(query_tokens):
        meaning = TOKEN_EXPANSIONS.get(token)
        if meaning:
            expanded.extend(tokenize(meaning))
    return list(dict.fromkeys(expanded))


class BM25Retriever:

    META_WEIGHT = 3.0

    def __init__(self, chunks: list[dict]) -> None:
        self.chunks = chunks
        self.docs = [
            tokenize(
                " ".join(
                    str(chunk.get(key, ""))
                    for key in ("article", "chapter", "part", "title", "text")
                )
            )
            for chunk in chunks
        ]
        self.meta_docs = [
            tokenize(
                " ".join(str(chunk.get(key, "")) for key in ("article", "chapter", "part", "title"))
            )
            for chunk in chunks
        ]
        self.by_jurisdiction: dict[str, list[int]] = {}
        for idx, chunk in enumerate(chunks):
            jurisdiction = chunk.get("jurisdiction") or ""
            self.by_jurisdiction.setdefault(jurisdiction, []).append(idx)
        self.article_first: dict[tuple[str, str], int] = {}
        for idx, chunk in enumerate(chunks):
            key = (chunk.get("jurisdiction") or "", chunk.get("article") or "")
            if key not in self.article_first:
                self.article_first[key] = idx
        self.n = len(chunks)
        self.avgdl = sum(len(doc) for doc in self.docs) / max(1, self.n)
        self.df: dict[str, int] = {}
        for doc in self.docs:
            for token in set(doc):
                self.df[token] = self.df.get(token, 0) + 1
        self.k1 = 1.5
        self.b = 0.75

    def _idf(self, token: str) -> float:
        return math.log((self.n - self.df[token] + 0.5) / (self.df[token] + 0.5) + 1)

    def _score(self, doc: list[str], query_tokens: list[str]) -> float:
        doc_len = max(1, len(doc))
        score = 0.0
        for token in set(query_tokens):
            if token not in self.df:
                continue
            freq = doc.count(token)
            denom = freq + self.k1 * (1 - self.b + self.b * doc_len / self.avgdl)
            score += self._idf(token) * freq * (self.k1 + 1) / denom
        return score

    def score_doc(self, idx: int, query_tokens: list[str]) -> float:
        body = self._score(self.docs[idx], query_tokens)
        meta = self._score(self.meta_docs[idx], query_tokens)
        return body + self.META_WEIGHT * meta

    def search(self, query: str, top_k: int = 3, jurisdiction: str | None = None) -> list[dict]:
        query_tokens = expand_query(query, tokenize(query))
        if not query_tokens:
            return []
        candidate_indices = (
            self.by_jurisdiction.get(jurisdiction, [])
            if jurisdiction is not None
            else list(range(self.n))
        )
        scored: list[tuple[int, float]] = []
        for idx in candidate_indices:
            score = self.score_doc(idx, query_tokens)
            if score > 0:
                scored.append((idx, score))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return [self._to_citation(idx, score, query_tokens) for idx, score in scored[:top_k]]

    def _to_citation(self, idx: int, score: float, query_tokens: list[str]) -> dict:
        chunk = self.chunks[idx]
        chunk_text = chunk["text"]
        full_text: str | None = None
        if chunk.get("type") == "fns_qa" and "Ответ:" in chunk_text:
            answer_text = chunk_text.split("Ответ:", 1)[1].strip()
            quote = make_quote(answer_text, query_tokens)
            full_text = answer_text
        else:
            quote = make_quote(chunk_text, query_tokens)
        citation = {
            "article": chunk.get("article", ""),
            "jurisdiction": chunk.get("jurisdiction"),
            "chapter": chunk.get("chapter"),
            "part": chunk.get("part"),
            "title": chunk.get("title"),
            "source_type": chunk.get("type"),
            "source_url": chunk.get("source_url"),
            "quote": quote,
            "score": round(score, 4),
        }
        if full_text is not None:
            citation["full_text"] = full_text
        return citation


    def first_chunk_of(self, jurisdiction: str | None, article: str) -> dict | None:
        idx = self.article_first.get((jurisdiction or "", article))
        if idx is None:
            return None
        return self._to_citation(idx, 0.0, [])


@lru_cache(maxsize=1)
def get_retriever() -> BM25Retriever:
    return BM25Retriever(get_all_chunks())


def search_corpus(query: str, top_k: int, jurisdiction: str | None = None) -> list[dict]:
    return get_retriever().search(query, top_k, jurisdiction)


def search_corpus_multi(variants: list[str], top_k: int, jurisdiction: str | None = None) -> list[dict]:
    retriever = get_retriever()
    merged: dict[int, float] = {}
    quote_tokens: list[str] = []
    for variant in variants:
        tokens = expand_query(variant, tokenize(variant))
        if not tokens:
            continue
        if not quote_tokens:
            quote_tokens = tokens
        candidates = (
            retriever.by_jurisdiction.get(jurisdiction, [])
            if jurisdiction is not None
            else list(range(retriever.n))
        )
        for idx in candidates:
            score = retriever.score_doc(idx, tokens)
            if score > 0:
                merged[idx] = merged.get(idx, 0.0) + score
    ranked = sorted(merged.items(), key=lambda pair: pair[1], reverse=True)[:top_k]
    return [retriever._to_citation(idx, score, quote_tokens) for idx, score in ranked]


def enrich_with_article_heads(citations: list[dict], limit: int = 10) -> list[dict]:
    retriever = get_retriever()
    seen: set[tuple[str, str]] = set()
    heads: list[dict] = []
    for citation in citations:
        key = (citation.get("jurisdiction"), citation["article"])
        if key in seen:
            continue
        seen.add(key)
        head = retriever.first_chunk_of(citation.get("jurisdiction"), citation["article"])
        if head is None:
            continue
        duplicate = any(
            other["article"] == head["article"]
            and other.get("part") == head.get("part")
            and other["quote"] == head["quote"]
            for other in citations
        )
        if not duplicate:
            heads.append(head)
    return (citations + heads)[:limit]
