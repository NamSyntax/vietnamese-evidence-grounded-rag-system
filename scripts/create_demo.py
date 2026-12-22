"""Build the bundled fictional, non-sensitive example with PyMuPDF's built-in fonts."""

from pathlib import Path

import pymupdf

PAGES = [
    (
        "Nghỉ phép và thời gian làm việc",
        [
            (
                "Nghỉ phép năm",
                "Mỗi năm nhân viên được nghỉ phép 12 ngày làm việc có hưởng lương. Số ngày nghỉ trong năm đầu tiên được tính theo số tháng làm việc thực tế.",
            ),
            (
                "Đăng ký nghỉ phép",
                "Nhân viên gửi yêu cầu trên cổng nhân sự trước ít nhất 3 ngày làm việc. Quản lý trực tiếp xác nhận trước khi kỳ nghỉ bắt đầu.",
            ),
            (
                "Giờ làm việc",
                "Văn phòng mở cửa từ thứ Hai đến thứ Sáu. Khung giờ làm việc chung của các nhóm là 09:00–12:00 và 13:30–17:30.",
            ),
        ],
    ),
    (
        "Làm việc từ xa và thiết bị",
        [
            (
                "Đăng ký làm việc từ xa",
                "Để làm việc từ xa, nhân viên đăng ký trên cổng nhân sự trước 16:00 ngày làm việc liền trước và chờ quản lý trực tiếp phê duyệt.",
            ),
            (
                "Lịch làm việc linh hoạt",
                "Mỗi nhân viên được làm việc từ xa tối đa 2 ngày mỗi tuần. Nhóm dự án có thể thống nhất ngày gặp mặt tại văn phòng.",
            ),
            (
                "Mượn thiết bị",
                "Khi cần mượn màn hình hoặc bàn phím, nhân viên gửi phiếu đến bộ phận hỗ trợ kỹ thuật và nhận thiết bị tại tầng 2.",
            ),
        ],
    ),
]


def build(path: Path) -> None:
    doc = pymupdf.open()
    dark = (0.06, 0.18, 0.18)
    green = (0.02, 0.44, 0.36)
    for n, (title, items) in enumerate(PAGES, 1):
        page = doc.new_page(width=595, height=842)
        page.draw_rect((0, 0, 595, 9), color=None, fill=green)
        page.insert_text(
            (50, 55), "AN NHIEN   /   PEOPLE & CULTURE", fontname="hebo", fontsize=10, color=green
        )
        page.insert_text(
            (475, 55), f"2026      /      0{n}", fontname="helv", fontsize=10, color=green
        )
        page.draw_line((50, 75), (545, 75), color=green, width=0.6)

        def box(y: float, text: str, size: int, color: str, bold: bool = False) -> None:
            room, _ = page.insert_htmlbox(
                (49, y, 546, y + 107),
                text,
                css=f"* {{font-family: sans-serif; font-weight: {'bold' if bold else 'normal'};color:{color};font-size:{size}pt;line-height:1.48;}}",
                scale_low=1,
            )
            if room < 0:
                raise ValueError(text)

        box(103, "Sổ tay nhân viên", 34, "#0f322f", True)
        box(165, title, 19, "#116856")
        for i, (heading, paragraph) in enumerate(items):
            y = 248 + 153 * i
            box(y, f"{i + 1}. {heading}", 16, "#0f322f", True)
            box(y + 36, paragraph, 13, "#304342")
        page.draw_line((50, 746), (545, 746), color=dark, width=0.45)
        box(766, "Tài liệu minh họa  ·  Công ty giả định An Nhiên", 10, "#476363")
    doc.subset_fonts()
    doc.save(path, deflate=True, garbage=4, no_new_id=True)
    doc.close()


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[1] / "data" / "handbook.pdf")
