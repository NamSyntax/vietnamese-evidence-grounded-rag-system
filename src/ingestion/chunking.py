"""Chunk the reading stream, not individual pages. Keep source coordinates intact."""

import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import replace
from itertools import groupby

from src.domain import Passage, Region

from .layout import Line

# The encoder uses its own tokenizer later. Bound both lexical tokens and unusually
# long runs here so indexing cannot silently lose the end of a huge paragraph.
MAX_TOKENS = 220
MAX_CHARS = 1150
_WORD = re.compile(r"\w+|[^\w\s]")
_ARTICLE = re.compile(r"^Điều\s*\d+[a-zđ]?\s*[.:](?:\s|$)", re.IGNORECASE)
_DIVISION = re.compile(r"^(Chương|Phần|Mục)\s+(?:\d+|[IVXLCDM]+)\b", re.IGNORECASE)
_CLAUSE = re.compile(r"^(\d{1,3})[.)]\s+")
_LIST = re.compile(r"^(?:[a-zđ]\)|[-*+•➢])\s+", re.IGNORECASE)


def _margin(line: Line) -> str:
    _, y0, _, y1 = line.region.rect
    if line.table or len(line.text) > 120 or (y0 > 0.09 and y1 < 0.92):
        return ""
    if _CLAUSE.match(line.text) or _ARTICLE.match(line.text):
        return ""
    return ("top" if y0 < 0.09 else "bottom") + line.text.casefold()


def body(pages: list[list[Line]]) -> Iterator[Line]:
    """Remove recurring margin furniture only on pages that also contain body text."""
    occurrences = Counter(key for page in pages for key in {_margin(line) for line in page} if key)
    for page in pages:
        if not page:
            continue
        kept = [line for line in page if occurrences[_margin(line)] < max(2, len(pages) * 0.4)]
        yield from kept or page


def _split(line: Line) -> Iterator[Line]:
    # A very wide table row or a PDF text object may itself exceed either budget.
    start = 0
    n = 0
    for token in _WORD.finditer(line.text):
        if n >= MAX_TOKENS or token.end() - start > MAX_CHARS:
            if part := line.text[start : token.start()].strip():
                yield replace(line, text=part)
            start = token.start()
            n = 0
            while token.end() - start > MAX_CHARS:
                yield replace(line, text=line.text[start : start + MAX_CHARS])
                start += MAX_CHARS
        n += 1
    if part := line.text[start:].strip():
        yield replace(line, text=part)


def _bounded(lines: Iterable[Line], heading: str, kind: str) -> Iterator[Passage]:
    parts: list[str] = []
    source: list[Region] = []
    length = tokens = 0
    for original in lines:
        for line in _split(original):
            count = len(_WORD.findall(line.text))
            if parts and (length + len(line.text) > MAX_CHARS or tokens + count > MAX_TOKENS):
                yield Passage("".join(parts), tuple(source), heading, kind)
                parts, source = [], []
                tokens = length = 0
            if parts:
                after_title = kind == "clause" and len(parts) == 1 and heading.endswith(parts[0])
                parts.append(
                    "\n"
                    if after_title
                    or line.table
                    or _LIST.match(line.text)
                    or _CLAUSE.match(line.text)
                    else " "
                )
            parts.append(line.text)
            source.append(line.region)
            length += len(line.text) + 1
            tokens += count
    if parts:
        yield Passage("".join(parts), tuple(source), heading, kind)


def chunk_pages(pages: list[list[Line]]) -> list[Passage]:
    """Preserve section and clause boundaries, including clauses crossing a page."""
    passages: list[Passage] = []
    block: list[Line] = []
    parents = ["", "", ""]
    article = ""
    clause = ""
    kind = "text"

    def flush() -> None:
        if block:
            heading = " › ".join(filter(None, (*parents, article, clause)))
            passages.extend(_bounded(block, heading, kind))
            block.clear()

    previous = 0
    for key, group in groupby(
        body(pages), lambda line: (line.region.page, line.table) if line.table else None
    ):
        if key:
            flush()
            head = next(group)
            title = " › ".join(filter(None, (*parents, article, clause)))
            for row in group:
                passages.extend(_bounded((head, row), title, "table"))
            previous = key[0]
            continue
        for line in group:
            text = line.text
            if previous and line.region.page > previous + 1:
                flush()
                article = clause = ""
                parents = ["", "", ""]
                kind = "text"
            elif (
                line.region.page != previous and block and block[-1].text.endswith((".", "!", "?"))
            ):
                flush()
                kind = "text"
                clause = ""
            previous = line.region.page
            if match := _DIVISION.match(text):
                flush()
                level = {"phần": 0, "chương": 1, "mục": 2}[match[1].lower()]
                parents[level:] = [text[:180]] + [""] * (2 - level)
                article = clause = ""
                kind = "text"
            elif _ARTICLE.match(text):
                flush()
                article = text[:220]
                clause = ""
                kind = "text"
            elif number := _CLAUSE.match(text):
                if block and (kind == "clause" or not _ARTICLE.match(block[0].text)):
                    flush()
                clause = f"Khoản {number[1]}" if article else ""
                if not article and line.bold and len(text) <= 120:
                    clause = text
                kind = "clause"
            elif _LIST.match(text):
                if kind == "text":
                    kind = "list"
            elif (line.bold or text.isupper()) and 4 <= len(text) <= 150:
                if block and article and block[0].text == article:
                    article = (article + " " + text)[:220]
                elif not article and not (block and _DIVISION.match(block[0].text)):
                    flush()
                    parents = ["", "", text]
                    kind = "text"
            block.append(line)
    flush()
    return passages
