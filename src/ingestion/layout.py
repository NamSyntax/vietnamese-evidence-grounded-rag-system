"""Read PDF text as visually ordered lines with PDF.js viewport coordinates."""

import re
import unicodedata
from dataclasses import dataclass, replace

import pymupdf

from src.domain import Region


@dataclass(frozen=True, slots=True)
class Line:
    text: str
    region: Region
    bold: bool = False
    table: int = 0


def _box(page: pymupdf.Page, bbox: tuple[float, ...]) -> tuple[float, float, float, float]:
    # Text coordinates are unrotated. PDF.js displays the page's rotation by default.
    rect = (pymupdf.Rect(bbox) * page.rotation_matrix) & page.rect
    w, h = page.rect.width, page.rect.height
    return rect.x0 / w, rect.y0 / h, rect.x1 / w, rect.y1 / h


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\u00ad", "").replace("\x00", "\ufffd"))
    return " ".join(text.split())


_STAMP = re.compile(
    r"^(?:Người ký|Ký bởi|Thời gian ký|Ngày ký|Signed by|Digitally signed by)\s*:", re.IGNORECASE
)
_GAZETTE = re.compile(r"^CÔNG BÁO\s*/\s*Số", re.IGNORECASE)
_PAGE = re.compile(r"(?:Trang\s*)?[-–]?\s*(\d{1,4})\s*[-–]?(?:\s*/\s*(\d{1,4}))?", re.IGNORECASE)


def read_lines(page: pymupdf.Page, textpage: pymupdf.TextPage | None = None) -> list[Line]:
    """Exclude stamp blocks, running gazette heads and printed margin numbers."""
    blocks = page.get_text("dict", textpage=textpage, flags=pymupdf.TEXT_MEDIABOX_CLIP)["blocks"]
    lines: list[Line] = []
    label = page.get_label() or ""
    for block in blocks:
        if block["type"] != 0:
            continue
        group = []
        for line in block["lines"]:
            spans = line["spans"]
            text = _clean("".join(s["text"] for s in spans))
            if "\ufffd" not in text and not any(c.isalnum() for c in text):
                continue
            coords = _box(page, line["bbox"])
            x0, y0, x1, y1 = coords
            if x0 >= x1 or y0 >= y1:
                continue
            if y0 < 0.09 or y1 > 0.92:
                if _GAZETTE.match(text):
                    continue
                if match := _PAGE.fullmatch(text):
                    # Some reports print year / page rather than page / total.
                    if 1900 <= int(match[1]) <= 2100:
                        if match[2] and 0 < int(match[2]) <= len(page.parent):
                            label = match[2]
                    else:
                        label = match[1]
                    continue
            if textpage is not None and len(text) <= 2 and not text.isdigit():
                continue
            region = Region(page.number + 1, coords, textpage is not None)
            # A fallback font for a few accented glyphs can lose the bold flag.
            bold_chars = sum(len(s["text"]) for s in spans if s["flags"] & pymupdf.TEXT_FONT_BOLD)
            group.append(Line(text, region, bold_chars > len(text) * 0.7))
        if group and _STAMP.match(group[0].text) and len(group) <= 7:
            continue
        lines.extend(group)
    return [replace(line, region=replace(line.region, label=label)) for line in lines]


def read_tables(page: pymupdf.Page, lines: list[Line], warnings: list[str]) -> list[Line]:
    """Keep a simple ruled table's first row and subsequent rows together."""
    paths = page.get_drawings()
    if len(paths) > 2000:
        warnings.append(f"Trang {page.number + 1} có bố cục phức tạp, cần kiểm tra thứ tự đọc.")
        return lines
    # Skip the common case of a running head with a horizontal rule.
    if not any(path["rect"].height > 20 for path in paths):
        return lines
    try:
        tables = page.find_tables(paths=paths).tables
        result = lines.copy()
        for number, table in enumerate(tables, 1):
            rows = table.extract()
            if not rows or len(rows) < 2 or len(rows[0]) < 2:
                continue
            if any(cell is None for row in rows for cell in row):
                warnings.append(f"Trang {page.number + 1} có bảng gộp ô, cần đối chiếu PDF gốc.")
                continue
            area = pymupdf.Rect(_box(page, table.bbox))
            table_lines = []
            for row, cells in zip(table.rows, rows, strict=True):
                text = " | ".join(_clean(cell) for cell in cells)
                if text.strip(" |"):
                    region = Region(
                        page.number + 1, _box(page, row.bbox), False, lines[0].region.label
                    )
                    table_lines.append(Line(text, region, table=number))
            if len(table_lines) >= 2:
                result = [line for line in result if not inside(line, area)]
                result.extend(table_lines)
        return result
    except (ValueError, RuntimeError, IndexError, TypeError, AttributeError):
        warnings.append(f"Trang {page.number + 1} không đọc được cấu trúc bảng, chỉ lấy chữ.")
        return lines


def inside(line: Line, area: pymupdf.Rect) -> bool:
    x0, y0, x1, y1 = line.region.rect
    return area.contains(pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2))


def reading_order(lines: list[Line]) -> list[Line]:
    """Read balanced two-column bands from left to right between full-width lines."""
    ordered = []
    left: list[Line] = []
    right: list[Line] = []

    def drain() -> None:
        if (
            len(left) >= 2
            and len(right) >= 2
            and (
                left[0].region.rect[1] < right[-1].region.rect[3]
                and right[0].region.rect[1] < left[-1].region.rect[3]
            )
        ):
            ordered.extend(left)
            ordered.extend(right)
        else:
            ordered.extend(sorted(left + right, key=position))
        left.clear()
        right.clear()

    def position(line: Line) -> tuple[float, float]:
        x, y, *_ = line.region.rect
        return round(y, 3), x

    for line in sorted(lines, key=position):
        x0, _, x1, _ = line.region.rect
        if line.table or (x0 < 0.515 and x1 > 0.485):
            drain()
            ordered.append(line)
        elif x1 <= 0.485:
            left.append(line)
        else:
            right.append(line)
    drain()
    return ordered
