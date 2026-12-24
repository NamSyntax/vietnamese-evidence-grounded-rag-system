# Đọc PDF tiếng Việt và kiểm tra bằng chứng

Mỗi đoạn giữ vị trí các dòng hoặc hàng bảng trong PDF gốc. Khi kiểm tra một câu trả lời, hãy mở vùng được tô trên trang, nhất là với số liệu từ ảnh quét. **Một trang có chữ trích xuất được vẫn có thể bị đọc sai.**

## Bật OCR khi chạy trực tiếp

Ảnh container đã có dữ liệu nhận dạng tiếng Việt. Nếu chạy bằng Python, thực hiện tại thư mục gốc của dự án rồi khởi động máy chủ từ cùng môi trường.

```sh
uv run python scripts/fetch_ocr.py .var/ocr
export TESSDATA_PREFIX="$PWD/.var/ocr"
uv run python -m pytest -q tests/test_pdf_loader.py
```

[Trình tải](../scripts/fetch_ocr.py) lấy `vie.traineddata` theo mã phiên bản và kiểm tra SHA-256 trước khi ghi. Mặc định dùng [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast), có thể thử [tessdata_best](https://github.com/tesseract-ocr/tessdata_best) ở thư mục khác bằng `--model best`. PyMuPDF gọi Tesseract tích hợp trên máy. Quá trình đọc PDF không tải mô hình hoặc gửi trang đến dịch vụ OCR.

Dùng `VEGRAG_OCR=false` để chỉ đọc lớp chữ. Khi thiếu dữ liệu tiếng Việt hoặc OCR thất bại, bộ đọc giữ phần có thể trích xuất và ghi cảnh báo kèm số trang. Nếu toàn bộ tệp trống, chỉ có dấu ký nhận diện được hoặc không còn đoạn nào đọc được, tác vụ báo lỗi. PDF cần mật khẩu phải được mở khóa trước khi tải lên.

## Cách tạo đoạn và tọa độ

1. [Bộ đọc](../src/ingestion/pdf_loader.py) ưu tiên lớp chữ. Trang rỗng, trang có ký tự thay thế hoặc ảnh chiếm tổng diện tích trên 22% trang được xem xét OCR. Trên trang hỗn hợp, dòng OCR có tâm nằm trong khung dòng chữ gốc được loại bớt để tránh lặp. `ocr_pages` liệt kê các trang thực sự đóng góp dòng OCR.
2. [Xử lý bố cục](../src/ingestion/layout.py) chuẩn hóa Unicode NFC, loại các mẫu chữ ký và tiêu đề Công báo, nhận diện dải hai cột, ghép hàng bảng có đường kẻ với hàng tiêu đề. Bảng gộp ô được giữ dưới dạng văn bản kèm cảnh báo. Với ảnh quét, bộ đọc chỉ lấy dòng chữ.
3. [Chia đoạn](../src/ingestion/chunking.py) lọc dòng lặp ở lề, nhận diện Phần, Chương, Mục, Điều và Khoản. Các điểm liệt kê giữ dấu xuống dòng. Một điều kiện chưa kết thúc có thể đi cùng nội dung ở trang kế tiếp. Trang không đọc được làm ngắt mạch. Giới hạn mỗi đoạn là 1.150 ký tự và 220 đơn vị từ hoặc dấu câu theo biểu thức chính quy. Token của từng mô hình được tính riêng ở bước sau.
4. `Region.page` bắt đầu từ 1 theo thứ tự trang của tệp. `label` là nhãn in hoặc nhãn PDF nếu nhận diện được. `rect` chứa `(x0, y0, x1, y1)` chuẩn hóa trong khoảng 0–1, gốc trên trái sau khi cắt và xoay trang. `ocr` đánh dấu nguồn nhận dạng. Một đoạn có thể dẫn đến nhiều vùng trên nhiều trang. Dòng quá dài bị tách vẫn trỏ về toàn dòng.

Mỗi tài liệu được đọc trong tiến trình con. Mặc định giới hạn 40 MiB khi tải lên, 500 trang, 1.200 giây cho bước đọc, 5 triệu ký tự và 250.000 dòng. Ảnh OCR dùng tối đa 200 dpi, giảm độ phân giải theo ngân sách khoảng 10 triệu điểm ảnh. Các ngưỡng tệp, trang và thời gian điều chỉnh qua `VEGRAG_MAX_UPLOAD_MB`, `VEGRAG_MAX_PAGES` và `VEGRAG_INGEST_TIMEOUT`.

## Đo lại trên bảy PDF công khai

```sh
export TESSDATA_PREFIX="$PWD/.var/ocr" OMP_THREAD_LIMIT=1
uv run --extra benchmark python -m benchmarks.ingestion .var/corpus --workers 3 --output .var/ingestion.json
```

Lệnh tải bảy PDF và tệp Parquet theo [danh sách nguồn và SHA-256](research-2026-12/reproduce.py). Chỉ PDF được đưa vào bộ đọc. Mỗi tệp chạy trong một tiến trình, tối đa ba tiến trình song song. Số giây dưới đây tính riêng từng tệp, bỏ qua tải xuống, lưu trữ và truy xuất. Máy đo dùng AMD Ryzen 9 8945HX, Python 3.12.16 và PyMuPDF 1.27.2.2.

| Tệp hoặc mã Công báo | Trang có vùng dẫn / tổng | Trang dùng OCR | Đoạn | Giây |
|---|---:|---:|---:|---:|
| `72.signed.pdf` | 134/134 | 134 | 806 | 237,14 |
| `59.signed.pdf` | 70/70 | 70 | 522 | 131,04 |
| `59tiep.pdf` | 71/71 | 71 | 432 | 134,70 |
| `31830` | 94/94 | 1 | 590 | 0,69 |
| `31833` | 74/74 | 0 | 399 | 0,28 |
| `33751` | 94/94 | 1 | 538 | 0,95 |
| `33754` | 70/70 | 0 | 420 | 0,61 |
| **Tổng** | **607/607** | **277** | **3707** | |

[Kết quả đầy đủ](../benchmarks/results/ingestion.json) gồm thời gian, độ dài đoạn lớn nhất và từng cảnh báo.

Bản Công báo `33751` có cảnh báo cấu trúc bảng ở trang 24. Hai trang 94 của `31830` và `33751` có cả chữ gốc và OCR, gồm phần thông tin xuất bản. [Mã đo](../benchmarks/ingestion.py) kiểm tra trực tiếp trường hợp câu số 49 trong [khảo sát ban đầu](research-2026-12/README.md). Điều kiện tính thời hạn và mốc 30 ngày nằm trong cùng đoạn, dẫn đến trang PDF 41–42, tương ứng số in 43–44.

**Giới hạn của phép đo.** Độ phủ ở đây đếm trang có ít nhất một vùng trong đoạn đã trích. Trên bản quét `72.signed.pdf` trang 34, kiểm tra thủ công thấy mốc 30 và 45 ngày được giữ, nhưng có từ dính liền và lỗi dấu. Lề trang, chữ ký, thứ tự đọc, tiêu đề và bảng đều dùng quy tắc suy đoán. Bố cục nhiều cột không đều, hình nhỏ bên cạnh lớp chữ, ảnh mờ, số liệu và ngoại lệ cần đối chiếu với bản gốc.

## Vì sao mặc định dùng fast ở 200 dpi?

```sh
uv run python scripts/fetch_ocr.py .var/ocr-best --model best
export OMP_THREAD_LIMIT=1
uv run python -m benchmarks.ocr .var/corpus .var/ocr --dpi 200
uv run python -m benchmarks.ocr .var/corpus .var/ocr --dpi 280
uv run python -m benchmarks.ocr .var/corpus .var/ocr-best --dpi 200
```

[Phép thử](../benchmarks/ocr.py) chuyển các trang PDF 2, 41, 42 của cả `31830` và `33751` thành ảnh rồi đối chiếu OCR với lớp chữ gốc trên cùng trang. [Kết quả sáu trang](../benchmarks/results/ocr.jsonl) cho thấy mô hình best tốn khoảng gấp năm lần thời gian với mức tăng F1 nhỏ trong mẫu này.

| Dữ liệu | DPI | F1 cụm ba ký tự | Chuỗi số tìm lại | Giây/trang |
|---|---:|---:|---:|---:|
| fast | 200 | 0,9415 | 96/98 | 1,62 |
| fast | 280 | 0,9402 | 94/98 | 1,73 |
| best | 200 | 0,9433 | 97/98 | 8,08 |

Sau khi chuẩn hóa NFC và khoảng trắng, F1 dựa trên số lần trùng các cụm ba ký tự, cộng theo từng trang. Chỉ số chuỗi số đếm số lần tìm lại dãy chữ số liên tiếp trên cùng trang. Dãy số vẫn có thể xuất hiện ở vị trí hoặc ngữ cảnh khác. Kết quả này chỉ dùng để chọn cấu hình ban đầu trên ảnh tạo từ PDF có lớp chữ. Chưa có bản chép tay chuẩn để đo độ chính xác trên toàn bộ 275 trang quét thật.
