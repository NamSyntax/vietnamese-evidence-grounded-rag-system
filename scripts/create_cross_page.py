# /// script
# requires-python = ">=3.12"
# dependencies = ["reportlab==5.2.0", "font-roboto==0.0.1"]
# ///
"""Rebuild the fictional library fixtures with `uv run scripts/create_cross_page.py`."""

from pathlib import Path

import font_roboto
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

WIDTH, HEIGHT = 444, 536
INK, SEA, BODY, MUTED = "#112F2C", "#046859", "#264543", "#466561"


def build(path: Path, *, complete: bool) -> None:
    pdf = Canvas(str(path), pagesize=(WIDTH, HEIGHT), pageCompression=1, invariant=1)
    pdf.setTitle("Đặt sách tại thư viện")
    pdf.setAuthor("Thư viện Hạt Mầm (giả định)")

    def text(
        y: int, value: str, size: int = 13, color: str = BODY, *, bold: bool = False, x: int = 36
    ) -> None:
        pdf.setFont("Roboto-Bold" if bold else "Roboto", size)
        if pdf.stringWidth(value) > WIDTH - x - 32:
            raise ValueError(f"Line too wide: {value}")
        pdf.setFillColor(HexColor(color))
        pdf.drawString(x, HEIGHT - y, value)

    def frame(number: int) -> None:
        # A two-leaf mark and identical running matter on both sides of the page break.
        pdf.setFillColor(HexColor(SEA))
        pdf.wedge(36, HEIGHT - 39, 59, HEIGHT - 16, 180, 90, stroke=0, fill=1)
        pdf.setFillColor(HexColor("#DB9D42"))
        pdf.wedge(40, HEIGHT - 34, 59, HEIGHT - 15, 270, 90, stroke=0, fill=1)
        text(36, "HẠT MẦM   /   HƯỚNG DẪN BẠN ĐỌC", 10, SEA, bold=True, x=68)
        text(36, f"{number:02}", 11, SEA, bold=True, x=394)
        pdf.setStrokeColor(HexColor("#BDD4CC"))
        pdf.setLineWidth(0.75)
        for y in [53, 488]:
            pdf.line(36, HEIGHT - y, 408, HEIGHT - y)
        text(513, "Tài liệu minh họa   /   Thư viện giả định Hạt Mầm", 10, MUTED, bold=True)

    def section(y: int, title: str, *lines: str) -> None:
        text(y, title, 16, INK, bold=True)
        for i, line in enumerate(lines):
            text(y + 27 + 20 * i, line)

    frame(1)
    text(109, "Đặt sách tại thư viện", 30, INK, bold=True)
    text(138, "Từ danh mục trực tuyến đến quầy mượn", 15, SEA)
    section(
        205,
        "1. Chọn cuốn sách",
        "Tìm theo tên sách hoặc tác giả trong danh mục trực tuyến.",
        "Mở trang chi tiết để xem chi nhánh còn sách.",
    )
    section(
        304,
        "2. Đăng ký nhận sách",
        "Chọn chi nhánh muốn đến lấy, kiểm tra địa chỉ email rồi",
        "nhấn Đặt sách. Thư viện sẽ gửi mã đặt sách qua email.",
    )
    section(408, "3. Thời gian giữ sách", "Thư viện giữ sách đã đặt cho bạn đọc trong")
    pdf.showPage()

    if complete:
        frame(2)
        text(96, "48 giờ kể từ khi gửi thông báo nhận sách.")
        section(
            161,
            "4. Nhận sách tại quầy",
            "Đến quầy mượn của chi nhánh đã chọn. Xuất trình thẻ",
            "thư viện và mã đặt sách để nhân viên đối chiếu.",
        )
        section(
            277,
            "5. Nhờ người khác nhận thay",
            "Gửi tên người nhận thay qua cổng bạn đọc. Khi đến quầy,",
            "người nhận cần cung cấp mã đặt sách và giấy ủy quyền.",
        )
        section(
            393,
            "6. Hủy lượt đặt",
            "Nếu không cần sách nữa, mở mục Sách đang chờ trong",
            "tài khoản và chọn Hủy để nhường lượt cho bạn đọc khác.",
        )
        pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "data"
    fonts = Path(font_roboto.__file__).parent / "files"
    for weight, family in [("Regular", "Roboto"), ("Bold", "Roboto-Bold")]:
        pdfmetrics.registerFont(TTFont(family, str(fonts / f"Roboto-{weight}.ttf")))
    build(directory / "across-pages.pdf", complete=True)
    build(directory / "first-page.pdf", complete=False)
