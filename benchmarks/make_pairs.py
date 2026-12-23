"""Emit the 60 synthetic development pairs. No model, remote documents or random state."""

import json

TEMPLATES = [
    (
        "hr",
        "Nhân sự nhóm {x} được nghỉ bao nhiêu ngày?",
        "Nhân sự nhóm {x} được nghỉ {n} ngày mỗi năm.",
        "Nhân sự nhóm {x} phải báo trước khi xin nghỉ.",
        "{n} ngày",
    ),
    (
        "hr",
        "Ai duyệt công tác phí của đơn vị {x}?",
        "Trưởng phòng {x} duyệt công tác phí của đơn vị {x}.",
        "Đơn vị {x} gửi phiếu công tác phí qua cổng nội bộ.",
        "Trưởng phòng {x}",
    ),
    (
        "hr",
        "Nhóm {x} nhận tiền thưởng vào ngày nào?",
        "Nhóm {x} nhận tiền thưởng vào ngày {n}/08.",
        "Tiền thưởng dành cho nhóm {x} phụ thuộc doanh số.",
        "{n}/08",
    ),
    (
        "operations",
        "Kho {x} đóng cửa lúc mấy giờ?",
        "Kho {x} đóng cửa lúc {n} giờ.",
        "Kho {x} đóng cửa vào cuối tuần.",
        "{n} giờ",
    ),
    (
        "operations",
        "Nhiệt độ tối đa cho kho {x} là bao nhiêu?",
        "Nhiệt độ tối đa cho kho {x} là {n} độ C.",
        "Kho {x} có cảm biến nhiệt độ ở cửa số 2.",
        "{n} độ",
    ),
    (
        "operations",
        "Địa chỉ nhận hàng của kho {x} ở đâu?",
        "Địa chỉ nhận hàng của kho {x} là số {n} đường Hoa Sữa.",
        "Kho {x} chỉ nhận hàng có hóa đơn.",
        "{n} đường Hoa Sữa",
    ),
    (
        "software",
        "Máy chủ {x} giữ nhật ký bao lâu?",
        "Máy chủ {x} giữ nhật ký trong {n} ngày.",
        "Nhật ký máy chủ {x} lưu trên ổ đĩa 1.",
        "{n} ngày",
    ),
    (
        "software",
        "Kích thước tệp tối đa trên cổng {x} là bao nhiêu MB?",
        "Kích thước tệp tối đa trên cổng {x} là {n} MB.",
        "Cổng {x} cho phép tải lên 3 tệp cùng lúc.",
        "{n} MB",
    ),
    (
        "software",
        "Máy {x} dùng giao thức nào để đồng bộ?",
        "Máy {x} dùng giao thức SFTP để đồng bộ.",
        "Máy {x} đồng bộ lúc nửa đêm.",
        "SFTP",
    ),
    (
        "library",
        "Thời hạn mượn sách ở thư viện {x} là bao nhiêu ngày?",
        "Thời hạn mượn sách ở thư viện {x} là {n} ngày.",
        "Thư viện {x} cho phép mượn 3 cuốn sách.",
        "{n} ngày",
    ),
    (
        "library",
        "Bạn đọc có được phép mang đồ ăn vào phòng {x} không?",
        "Bạn đọc không được phép mang đồ ăn vào phòng {x}.",
        "Bạn đọc đến phòng {x} phải xuất trình thẻ.",
        "không",
    ),
    (
        "library",
        "Lệ phí cấp thẻ tại thư viện {x} là bao nhiêu?",
        "Lệ phí cấp thẻ tại thư viện {x} là {n}.000 đồng.",
        "Thư viện {x} cấp thẻ đọc sách sau 2 ngày.",
        "{n}.000 đồng",
    ),
]

if __name__ == "__main__":
    for idx, (family, question, evidence, distractor, required) in enumerate(TEMPLATES):
        for i, x in enumerate(("Hải Âu", "Bình An", "Vạn Hạnh", "Ngọc Lan", "Minh Tâm")):
            q, e, d, r = (
                s.format(x=x, n=i + 15) for s in (question, evidence, distractor, required)
            )
            print(
                json.dumps(
                    dict(
                        id=f"dev-{idx * 5 + i + 1:02}",
                        family=family,
                        question=q,
                        evidence=e,
                        distractor=d,
                        required=[r],
                    ),
                    ensure_ascii=False,
                )
            )
