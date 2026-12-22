"""Sparse lexical search for Vietnamese text. Uses no model or network service."""

import re
import unicodedata
from collections import Counter, defaultdict
from math import log1p

from src.domain import Chunk

_WORDS = re.compile(r"[^\W_]+")
_ARTICLE = re.compile(r"\bdieu\s+(\d+[a-z]?)\b")
_CLAUSE = re.compile(r"\bkhoan\s+(\d+[a-z]?)\b")
_NUMBERED = re.compile(r"(?:^|\n)\s*(\d+[a-z]?)\.\s")
_CODE = re.compile(r"\b\d+/(?:\d{4}/)?[a-z]+[a-z0-9]*(?:-[a-z0-9]+)*\b")
_ABBREVIATIONS = {
    "ubnd": "ủy ban nhân dân",
    "hđnd": "hội đồng nhân dân",
    "hdnd": "hội đồng nhân dân",
    "bhxh": "bảo hiểm xã hội",
    "bhyt": "bảo hiểm y tế",
    "tnhh": "trách nhiệm hữu hạn",
    "hđqt": "hội đồng quản trị",
    "hdqt": "hội đồng quản trị",
    "gpmt": "giấy phép môi trường",
    "đtm": "đánh giá tác động môi trường",
    "pccc": "phòng cháy chữa cháy",
}


def remove_accents(text: str) -> str:
    """Vietnamese Đ/đ are independent letters, not Unicode combining marks."""
    decomposed = unicodedata.normalize("NFD", text).replace("Đ", "D").replace("đ", "d")
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def index_text(chunk: Chunk, include_headings: bool) -> str:
    if include_headings and chunk.heading and not chunk.text.startswith(chunk.heading):
        return f"{chunk.heading}\n{chunk.text}"
    return chunk.text


def _terms(text: str) -> list[str]:
    terms = _WORDS.findall(normalize(text))
    for term in set(terms).intersection(_ABBREVIATIONS):
        terms.extend(_ABBREVIATIONS[term].split())
    return terms


def _references(text: str) -> set[str]:
    """Extra terms preserve legal identifiers that would otherwise split into single words."""
    folded = remove_accents(normalize(text))
    articles = set(_ARTICLE.findall(folded))
    clauses = set(_CLAUSE.findall(folded))
    clauses.update(_NUMBERED.findall(folded))
    refs = {f"#code:{code}" for code in _CODE.findall(folded)}
    refs.update(f"#article:{article}" for article in articles)
    # Avoid manufacturing associations between multiple articles mentioned in a passage.
    if len(articles) == 1:
        article = articles.pop()
        refs.update(f"#clause:{article}/{clause}" for clause in clauses)
    return refs


class BM25:
    """Immutable inverted index. Folded terms provide recall, accented forms break ties."""

    def __init__(self, chunks: list[Chunk], include_headings: bool = True):
        postings: dict[str, list[tuple[str, int]]] = defaultdict(list)
        lengths: dict[str, int] = {}
        for chunk in chunks:
            text = index_text(chunk, include_headings)
            words = _terms(text)
            lengths[chunk.id] = len(words)
            counts: Counter[str] = Counter()
            for word in words:
                folded = remove_accents(word)
                counts[folded] += 1
                if word != folded:
                    counts["=" + word] += 1
            # A law code may appear only in the document title.
            counts.update(_references(text + "\n" + chunk.name))
            for term, count in counts.items():
                postings[term].append((chunk.id, count))

        n = len(chunks)
        average = (sum(lengths.values()) / max(1, n)) or 1.0
        k1, b = 1.2, 0.75
        lengths_factor = {key: k1 * (1 - b + b * size / average) for key, size in lengths.items()}
        self._index: dict[str, list[tuple[str, float]]] = {}
        for term, entries in postings.items():
            df = len(entries)
            idf = log1p((n - df + 0.5) / (df + 0.5))
            self._index[term] = [
                (key, idf * count * (k1 + 1) / (count + lengths_factor[key]))
                for key, count in entries
            ]

    def search(self, query: str, limit: int) -> dict[str, float]:
        terms: dict[str, float] = {}
        for word in _terms(query):
            folded = remove_accents(word)
            terms[folded] = 1.0
            if folded != word:
                terms["=" + word] = 0.35
        for ref in _references(query):
            terms[ref] = 3.0

        scores: dict[str, float] = defaultdict(float)
        for term, weight in sorted(terms.items()):
            for key, score in self._index.get(term, ()):
                scores[key] += weight * score
        return dict(sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:limit])
