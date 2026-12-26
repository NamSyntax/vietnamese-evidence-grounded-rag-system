# Kiểm tra bằng chứng từ PDF đến ngữ cảnh trả lời

[Mã chạy](../benchmarks/audit.py) · [420 dòng số liệu](../benchmarks/results/audit.csv) · [So sánh các bộ xếp hạng](retrieval.md)

**Trong 238 câu có đáp án và căn được đầy đủ tham chiếu, ứng dụng mặc định đưa đúng tệp vào ngữ cảnh cho cả 238 câu. Chỉ 196 câu giữ đủ văn bản theo ngưỡng 90%, và 180 câu giữ nguyên từng đoạn tham chiếu.** Tìm đúng tài liệu vẫn có thể bỏ sót điều kiện quan trọng. Các con số này đo ngữ cảnh đầu vào, chưa chấm nội dung trả lời.

## Phạm vi và cách đo

Dùng toàn bộ 420 dòng trong [bảng train công khai](https://huggingface.co/datasets/NamSyntax/Vietnamese-Legal-QA-RAG/tree/c07a3f1f812738bcf40b7ad4d709be9d174b19f6). Chép bốn PDF Công báo có lớp chữ vào thư viện tạm, tắt OCR như [thí nghiệm truy xuất](retrieval.md), thu được 1.947 đoạn. Không thay đổi thư viện người dùng. Không dùng mô hình tải ngoài, GPU hoặc dịch vụ mạng khi truy vấn.

- **Đối chiếu tài liệu.** Theo [phương pháp gốc](research-2026-12/experiment.md), chuẩn hóa NFC, chữ thường, bỏ dấu câu, giữ dấu tiếng Việt, bỏ tiền tố đánh số đoạn. So khớp nguyên văn với từng PDF đã lọc đầu trang. Trong 484 tham chiếu, 473 khớp duy nhất một PDF, 11 chưa khớp. Một câu được xem là căn đủ khi mọi tham chiếu đều khớp. Nếu có tham chiếu chỉ khớp sau khi nối các trang trong cùng tệp, câu thuộc nhóm qua trang.
- **Truy xuất thực tế.** Gọi [Application.ask](../src/application/qa.py) với bốn tệp đã chọn, không lịch sử và bỏ qua bộ nhớ đệm câu trả lời. Theo dõi lần tìm BM25 đầu tiên, tám đoạn sau loại trùng, danh sách sau bước bổ sung có điều kiện và các đoạn [Generator.budget](../src/generation/generator.py) thực sự chuyển cho bộ trả lời trích xuất. Mặc định dành 896 trong 4.096 đơn vị ngân sách cho đầu ra và ước tính chi phí đầu vào bằng số ký tự của các tin nhắn chia hai, làm tròn xuống. Đây là cách ước tính của chế độ trích xuất, chưa đo bằng tokenizer của LLM.
- **Đạt ngưỡng 90%.** Với từng tham chiếu, ít nhất 90% tập chuỗi năm từ liên tiếp phải có trong hợp các đoạn đã lấy. Không tạo chuỗi bắc qua ranh giới giữa hai đoạn. Tất cả tham chiếu của một câu đều phải đạt. Chỉ chấm nội dung đoạn, bỏ tiêu đề thêm vào khi xếp hạng. Một con số hoặc từ phủ định vẫn có thể bị thiếu.
- **Khớp nguyên đoạn.** Mỗi tham chiếu phải hiện diện trọn vẹn sau chuẩn hóa trong một đoạn. Các tham chiếu khác nhau có thể nằm ở các đoạn khác nhau. Văn bản tham chiếu có thể chứa nội dung dài hơn câu trả lời cần thiết.

## Kết quả theo từng bước

Mỗi ô đếm số câu. Từ cột toàn kho đến ngữ cảnh dùng ngưỡng 90%. Cột cuối chấm nguyên đoạn trên chính ngữ cảnh sau đóng gói. Hai cách phân nhóm theo loại câu hỏi và vị trí trang cùng chia 238 câu đã căn đủ.

| Nhóm | Câu | Toàn kho | Top 50 | Top 8 | Sau bổ sung | Ngữ cảnh | Nguyên đoạn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Có đáp án, đã căn đủ | 238 | 235 | 222 | 194 | 200 | 196 | 180 |
| Trực tiếp | 140 | 137 | 132 | 124 | 125 | 125 | 121 |
| Nhiều bước | 98 | 98 | 90 | 70 | 75 | 71 | 59 |
| Mỗi tham chiếu gọn trong một trang | 212 | 210 | 200 | 174 | 179 | 176 | 166 |
| Có tham chiếu qua trang | 26 | 25 | 22 | 20 | 21 | 20 | 14 |
| Có đáp án, chưa căn đủ | 7 | 6 | 6 | 4 | 6 | 6 | 1 |
| Tổng có đáp án | 245 | 241 | 228 | 198 | 206 | 202 | 181 |
| Nhãn thiếu đáp án, chỉ đo đoạn liên quan | 175 | 174 | 156 | 137 | 144 | 139 | 118 |

**Bước bổ sung và đóng gói.** Trong 238 câu đã căn đủ, 51 câu được thêm đoạn. Sáu câu chuyển từ trượt sang đạt ở dòng 23, 281, 323, 397, 407 và 410. Sau đóng gói, bốn câu mất độ phủ ở dòng 43, 155, 164 và 397, đều thuộc nhóm nhiều bước. Dòng 49 giữ trọn đoạn tham chiếu vắt qua hai trang PDF 41–42. Có thể ưu tiên kiểm tra bốn ca bị loại khi thay đổi chiến lược đóng gói.

**Bảy câu chưa căn đủ.** Các dòng 11, 37, 113 và 347 đạt ngưỡng ngay ở top 8. Dòng 263 và 327 đạt sau bước bổ sung. Dòng 195 trượt ngay cả khi xét toàn kho. Dòng 113 khớp nguyên đoạn ở văn bản ứng dụng, dù cách đọc toàn văn dùng làm mốc đối chiếu chưa khớp. Giữ riêng nhóm này vì hai cách trích xuất có thể tạo văn bản khác nhau.

**175 câu gắn nhãn thiếu đáp án.** Trong đó, 171 câu có thể căn đủ đoạn liên quan với PDF và bốn dòng 12, 84, 316, 364 chưa căn đủ. Tìm được đoạn liên quan cho 139 câu sau đóng gói không cho biết trong tài liệu có thật sự thiếu câu trả lời hay hệ thống có từ chối đúng hay không. Cần nhãn độc lập trên toàn bộ tài liệu để chấm hai câu hỏi này.

## Kiểm tra đúng nguồn và giới hạn của chỉ số

Trong 238 câu có đáp án đã căn đủ, các tệp chứa tham chiếu đều có mặt ở cả top 50 và ngữ cảnh cuối. Với chỉ bốn tệp, phép kiểm tra này dễ đạt. Vì vậy, chấm thêm từng tham chiếu, chỉ cho phép lấy các chuỗi năm từ từ đúng PDF đã đối chiếu. **Recall@50 theo tham chiếu** là 277/297 (93,3%), tính tổng tham chiếu đạt ngưỡng 90% chia tổng tham chiếu đã căn của 238 câu. Sau đóng gói còn 249/297 (83,8%). Đây là phép đo theo tham chiếu văn bản, chưa có tập nhãn liên quan độc lập cho từng đoạn mà v1 tạo ra để tính nDCG@10.

Khi yêu cầu mọi tham chiếu đều đạt và đúng nguồn, số câu đạt sau đóng gói giảm từ 196 xuống 195. Dòng 376 minh họa rủi ro của phép hợp văn bản. Các cụm từ lặp trong tệp khác đã giúp chạm ngưỡng dù phần lấy từ tệp chứa tham chiếu chưa đủ. Thí nghiệm dùng hai luật và cùng tập train với nghiên cứu trước. Không suy rộng các tỷ lệ này sang tài liệu ngoài tập.

## Chạy lại

Từ thư mục gốc với Python 3.12 và `uv`. Lần đầu tải các tệp công khai theo [danh sách SHA-256](research-2026-12/reproduce.py). Mã kiểm tra lại cờ căn chỉnh của 245 câu có đáp án với [bảng gốc](research-2026-12/evidence.csv).

```bash
uv run --locked --extra benchmark python -m benchmarks.audit .var/corpus --output .var/audit.csv
cmp benchmarks/results/audit.csv .var/audit.csv
```

Trong [CSV](../benchmarks/results/audit.csv), `row` đánh số từ 1. `answerable` và `multihop` là nhãn gốc, `searched` cho biết có truy xuất, `added` và `packed` đếm số đoạn bổ sung và số đoạn đã đóng gói. `references` đếm tham chiếu. `in_full` và `in_pages` ghi kết quả căn chỉnh. `pool90` xét toàn kho. `all90_*` và `exact_*` kiểm tra độ phủ và nguyên đoạn. `docs_*` kiểm tra có mặt đúng tệp, `refs90_*` đếm tham chiếu đạt ngưỡng từ đúng tệp. Hai nhóm cột cuối dùng −1 khi không thể xác định đầy đủ nguồn.
