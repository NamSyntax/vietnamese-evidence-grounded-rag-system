from pathlib import Path

import pymupdf
import pytest

from src.domain import Region
from src.ingestion.chunking import MAX_CHARS, MAX_TOKENS, chunk_pages
from src.ingestion.layout import Line
from src.ingestion.pdf_loader import extract_pdf


def save(document, tmp_path: Path, **options) -> Path:
    file = tmp_path / "source.pdf"
    document.save(file, **options)
    document.close()
    return file


def add_scan(page) -> None:
    with pymupdf.open() as source:
        sheet = source.new_page(width=400, height=250)
        sheet.insert_text((22, 75), "Thoi han xu ly la 345 ngay.", fontsize=22)
        sheet.insert_text((22, 108), "Van ban cua co quan A.", fontsize=22)
        page.insert_image(pymupdf.Rect(0, 0, 400, 250), pixmap=sheet.get_pixmap(dpi=200))


def test_discard_headers_but_keep_legal_conditions_and_printed_labels(tmp_path):
    doc = pymupdf.open()
    sections = [
        "<p>Chương IV</p><p>Điều 43. Thời gian</p><p>4. Kể từ khi nhận hồ sơ:</p>",
        "<p>a) Tối đa 45 ngày.</p><p>b) Tối đa 30 ngày.</p><p>5. Ngoại lệ.</p>",
    ]
    for number, html in enumerate(sections, 43):
        page = doc.new_page()
        page.insert_text((30, 35), "Recurring running head")
        page.insert_text((450, 35), str(number))
        page.insert_htmlbox(pymupdf.Rect(45, 120, 550, 650), html)
    result = extract_pdf(save(doc, tmp_path), ocr=False)
    assert not result.warnings
    assert len(result.passages) == 3
    _, clause, following = result.passages
    assert all("Recurring" not in p.text for p in result.passages)
    assert "Kể từ khi nhận hồ sơ:" in clause.text
    assert "a) Tối đa 45 ngày." in clause.text
    assert "b) Tối đa 30 ngày." in clause.text
    assert "Ngoại lệ" not in clause.text
    assert clause.heading == "Chương IV › Điều 43. Thời gian › Khoản 4"
    assert following.heading.endswith("Khoản 5")
    assert {(r.page, r.label) for r in clause.regions} == {(1, "43"), (2, "44")}


def test_distinct_duplicate_pages_and_blank_gaps(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((60, 200), "Duplicate text.")
    doc.new_page().insert_text((60, 200), "Duplicate text.")
    doc.new_page().insert_text((60, 200), "One half of a sentence")
    doc.new_page()
    doc.new_page().insert_text((60, 200), "Different evidence.")
    result = extract_pdf(save(doc, tmp_path), ocr=False)
    assert [p.regions[0].page for p in result.passages] == [1, 2, 3, 5]
    assert result.passages[0].text == result.passages[1].text
    assert "Trang 4" in result.warnings[0]


def test_report_page_label_and_numbered_heading_with_accent_fallback(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((440, 45), "2026  /  01")
    page.insert_htmlbox(
        pymupdf.Rect(45, 120, 550, 450),
        "<p><b>1. Nghỉ phép năm</b></p><p>Đơn phải có xác nhận.</p>",
    )
    passage = extract_pdf(save(doc, tmp_path), ocr=False).passages[0]
    assert passage.heading == "1. Nghỉ phép năm"
    assert passage.text == "1. Nghỉ phép năm\nĐơn phải có xác nhận."
    assert {r.label for r in passage.regions} == {"01"}


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_highlight_rect_matches_visual_crop_and_rotation(tmp_path, rotation):
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=700)
    page.insert_text((130, 210), "Reference")
    page.set_cropbox(pymupdf.Rect(80, 105, 555, 650))
    page.set_rotation(rotation)
    path = save(doc, tmp_path)
    region = extract_pdf(path, ocr=False).passages[0].regions[0]
    assert region.page == 1 and not region.ocr
    with pymupdf.open(path) as src:
        page = src[0]
        b = page.search_for("Reference")[0] * page.rotation_matrix
        w, h = page.rect.width, page.rect.height
        assert region.rect == pytest.approx((b.x0 / w, b.y0 / h, b.x1 / w, b.y1 / h))


def test_two_columns_read_top_to_bottom_then_left_to_right(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    for y, word in [(115, "one"), (135, "two"), (155, "three")]:
        page.insert_text((322, y), "Right " + word)
        page.insert_text((40, y), "Left " + word)
    result = extract_pdf(save(doc, tmp_path), ocr=False)
    assert result.passages[0].text == "Left one Left two Left three Right one Right two Right three"


def test_table_preserves_column_context_and_links_each_row_to_its_header(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    for x in (45, 220, 430):
        page.draw_line((x, 150), (x, 260))
    for y in (150, 185, 220, 260):
        page.draw_line((45, y), (430, y))
    for i, row in enumerate([["Location", "Seats"], ["Hall A", "72"], ["Hall B", "31"]]):
        for j, cell in enumerate(row):
            page.insert_text((65 + j * 175, 170 + i * 35), cell)
    passages = extract_pdf(save(doc, tmp_path), ocr=False).passages
    assert [p.text for p in passages] == [
        "Location | Seats\nHall A | 72",
        "Location | Seats\nHall B | 31",
    ]
    assert all(p.kind == "table" and len(p.regions) == 2 for p in passages)
    assert passages[0].regions[0] == passages[1].regions[0]
    assert passages[0].regions[1] != passages[1].regions[1]


@pytest.mark.parametrize("text", ["abc " * 1500, "abc" * 3000, "! " * 800 + "tail"])
def test_hard_budget_preserves_even_unpunctuated_content(text):
    line = Line(text, Region(1, (0.1, 0.1, 0.8, 0.2)))
    chunks = chunk_pages([[line]])
    assert len(chunks) > 1
    assert all(
        len(chunk.text) <= MAX_CHARS and len(chunk.text.split()) <= MAX_TOKENS for chunk in chunks
    )
    assert "".join(chunk.text.replace(" ", "") for chunk in chunks) == text.replace(" ", "")


def test_unreadable_pages_produce_actionable_warnings(tmp_path, monkeypatch):
    doc = pymupdf.open()
    doc.new_page().insert_text((80, 90), "Useful section.")
    add_scan(doc.new_page(width=400, height=250))
    monkeypatch.setenv("TESSDATA_PREFIX", str(tmp_path / "missing"))
    result = extract_pdf(save(doc, tmp_path))
    assert result.pages == 2 and not result.ocr_pages
    assert [p.text for p in result.passages] == ["Useful section."]
    assert "Trang 2" in result.warnings[0] and "vie.traineddata" in result.warnings[0]


def test_digital_signature_is_not_the_document(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=250)
    add_scan(page)
    page.insert_text((80, 19), "Digitally signed by: Example")
    with pytest.raises(ValueError, match="OCR"):
        extract_pdf(save(doc, tmp_path), ocr=False)


@pytest.mark.integration
def test_ocr_reads_pixels_and_keeps_real_text(tmp_path):
    import os

    if not (Path(os.getenv("TESSDATA_PREFIX", "")) / "vie.traineddata").is_file():
        pytest.skip("Set TESSDATA_PREFIX to run the real Vietnamese OCR integration test")
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=350)
    add_scan(page)
    page.insert_text((45, 275), "Native caption", fontsize=13)
    result = extract_pdf(save(doc, tmp_path))
    joined = " ".join(p.text for p in result.passages)
    assert result.ocr_pages == [1]
    assert "345" in joined and joined.count("Native caption") == 1
    assert {r.ocr for p in result.passages for r in p.regions} == {True, False}


def test_limits_encryption_and_broken_pdf(tmp_path):
    file = tmp_path / "not.pdf"
    file.write_bytes(b"not a PDF")
    with pytest.raises(ValueError):
        extract_pdf(file)
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    with pytest.raises(ValueError, match="1 trang"):
        extract_pdf(save(doc, tmp_path), max_pages=1)
    doc = pymupdf.open()
    doc.new_page().insert_text((70, 70), "Private")
    locked = save(
        doc,
        tmp_path,
        encryption=pymupdf.mupdf.PDF_ENCRYPT_AES_256,
        owner_pw="fixture",
        user_pw="test",
    )
    with pytest.raises(ValueError, match="mật khẩu"):
        extract_pdf(locked)
