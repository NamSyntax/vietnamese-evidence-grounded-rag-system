"""Stable contracts shared by extraction, persistence, search and citations."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Region:
    page: int  # 1-based PDF page, independent from printed labels
    rect: tuple[float, float, float, float]  # normalized x0, y0, x1, y1
    ocr: bool = False
    label: str = ""


@dataclass(frozen=True, slots=True)
class Passage:
    text: str
    regions: tuple[Region, ...]
    heading: str = ""
    kind: str = "text"


@dataclass(frozen=True, slots=True)
class Extraction:
    pages: int
    passages: list[Passage]
    warnings: list[str]
    ocr_pages: list[int]


@dataclass(frozen=True, slots=True)
class Chunk:
    id: str
    document_id: str
    version: str
    name: str
    position: int
    text: str
    regions: tuple[Region, ...]
    heading: str = ""
    kind: str = "text"


@dataclass(frozen=True, slots=True)
class Hit:
    chunk: Chunk
    score: float
