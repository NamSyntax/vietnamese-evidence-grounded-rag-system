"""Bounded, local PDF extraction. Run in a worker process, never a request thread."""

import math
import os
from pathlib import Path

import pymupdf

from src.domain import Extraction

from .chunking import chunk_pages
from .layout import Line, inside, read_lines, read_tables, reading_order

_MAX_PIXELS = 10_000_000
_MAX_CHARS = 5_000_000


def _ocr_data() -> str | None:
    try:
        directory = pymupdf.get_tessdata(os.getenv("TESSDATA_PREFIX"))
    except (RuntimeError, OSError):
        return None
    return directory if (Path(directory) / "vie.traineddata").is_file() else None


def _ocr(page: pymupdf.Page, directory: str) -> list[Line]:
    area = page.rect.width * page.rect.height
    # Bound the pixmap before rendering even when page dimensions are exceptional.
    dpi = min(200, int(72 * math.sqrt(_MAX_PIXELS / area)))
    if dpi < 72 or max(page.rect.width, page.rect.height) * dpi > 72 * 12000:
        raise ValueError("Kích thước trang quá lớn để OCR.")
    text = page.get_textpage_ocr(language="vie", tessdata=directory, dpi=dpi, full=True)
    return read_lines(page, text)


def _page(page: pymupdf.Page, ocr: bool, directory: str | None, warnings: list[str]) -> list[Line]:
    n = page.number + 1
    lines = read_lines(page)
    damaged = any("\ufffd" in line.text for line in lines)
    if damaged:
        lines = [line for line in lines if "\ufffd" not in line.text]
    image_area = sum(
        (pymupdf.Rect(i["bbox"]) * page.rotation_matrix & page.rect).get_area()
        for i in page.get_image_info()
    )
    # A scan with only a signature, watermark or caption can still have a text layer.
    large_image = image_area > 0.22 * page.rect.get_area()
    if damaged or not lines or large_image:
        if not lines and not damaged and not image_area and not page.get_drawings():
            warnings.append(
                f"Trang {n} trống hoặc chỉ có thông tin ký, không có nội dung để lập chỉ mục."
            )
            return []
        if not ocr or not directory:
            why = "OCR đã tắt" if not ocr else "thiếu vie.traineddata (TESSDATA_PREFIX)"
            warnings.append(f"Trang {n} có phần chưa đọc được, {why}.")
        else:
            try:
                detected = _ocr(page, directory)
                # Retain exact native text in mixed pages. Avoid indexing it twice.
                areas = [pymupdf.Rect(line.region.rect) for line in lines]
                extra = [line for line in detected if not any(inside(line, a) for a in areas)]
                letters = sum(c.isalpha() for line in extra for c in line.text)
                if letters >= 4:
                    lines.extend(extra)
                    if letters < 20:
                        warnings.append(f"Trang {n} nhận diện được rất ít chữ, cần đối chiếu ảnh.")
                elif not lines or damaged:
                    warnings.append(f"Trang {n} không nhận diện được chữ bằng OCR.")
            except (RuntimeError, ValueError, OSError):
                warnings.append(f"Trang {n} gặp lỗi OCR, cần kiểm tra ảnh và dữ liệu tiếng Việt.")
    if lines and not large_image:
        lines = read_tables(page, lines, warnings)
    return reading_order(lines)


def extract_pdf(path: Path, *, ocr: bool = True, max_pages: int = 500) -> Extraction:
    """Extract evidence from a PDF. Never report a signature-only file as indexed."""
    warnings: list[str] = []
    pages: list[list[Line]] = []
    ocr_pages: list[int] = []
    try:
        doc = pymupdf.open(path)
    except (pymupdf.FileDataError, RuntimeError, ValueError, OSError) as exc:
        raise ValueError("Không thể mở tệp PDF. Hãy kiểm tra tệp gốc.") from exc
    with doc:
        if not doc.is_pdf or doc.needs_pass or not doc.page_count:
            raise ValueError("Cần tệp PDF hợp lệ, có nội dung và không đặt mật khẩu.")
        if doc.page_count > max_pages:
            raise ValueError(f"PDF vượt giới hạn {max_pages} trang.")
        directory = _ocr_data() if ocr else None
        total = 0
        line_count = 0
        for i in range(doc.page_count):
            try:
                lines = _page(doc[i], ocr, directory, warnings)
            except (RuntimeError, ValueError, OSError, ArithmeticError, IndexError):
                warnings.append(f"Trang {i + 1} bị lỗi và chưa được lập chỉ mục.")
                lines = []
            total += sum(len(line.text) for line in lines)
            line_count += len(lines)
            if total > _MAX_CHARS or line_count > 250_000:
                raise ValueError("PDF có quá nhiều ký tự. Vui lòng chia nhỏ tài liệu.")
            if any(line.region.ocr for line in lines):
                ocr_pages.append(i + 1)
            pages.append(lines)
    passages = chunk_pages(pages)
    if not passages:
        why = warnings[0] if warnings else "Không có nội dung."
        raise ValueError(f"Không đọc được văn bản trong PDF. {why}")
    return Extraction(len(pages), passages, warnings, ocr_pages)
