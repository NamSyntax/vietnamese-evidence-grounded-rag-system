# Độ trễ hỏi đáp và ảnh hưởng của việc nạp PDF

Ở mức bốn yêu cầu đồng thời, p95 để nhận câu trả lời hoàn chỉnh là **17,54 ms** khi chỉ hỏi và **26,12 ms** khi phiên khác liên tục nạp PDF. Cả hai lượt đều chạy BM25 và trích nguyên văn trên CPU, tắt bộ nhớ đệm câu trả lời. Tất cả 1.200 yêu cầu trong nhóm này đều trả đúng chi tiết và dẫn đúng trang của tài liệu mẫu.

Phép đo dùng [Sổ tay nhân viên](../data/handbook.pdf) dài hai trang với tám đoạn văn bản. Kết quả mô tả chi phí của một truy vấn ngắn qua HTTP trên cùng máy. Với PDF lớn, OCR, BGE-M3, reranker, Ollama hoặc máy chủ từ xa, cần đo lại trên cấu hình triển khai.

## Kết quả

Mỗi hàng gồm 200 câu hỏi, sau tám lượt khởi động cho mỗi cấu hình. Hai cột độ trễ tính bằng mili giây, ghi **p50 / p95**. Cột “Đang nạp” đếm số câu bắt đầu trong lúc phiên khác báo trạng thái `processing`. Các khoảng giữa hai lần nạp vẫn tính vào kết quả toàn hàng. Cột “Câu/giây” chỉ tính câu trả lời thành công.

### Tắt bộ nhớ đệm câu trả lời

[Chi tiết từng lượt đo](../benchmarks/results/load.json). Chỉ mục BM25 đã được khởi tạo.

| Đồng thời | Nạp PDF nền | Đang nạp | TTFT | Hoàn chỉnh | Câu/giây | Lỗi |
|---:|:---:|---:|---:|---:|---:|---:|
| 1 | Tắt | 0 | 3,59 / 4,40 | 4,10 / 4,99 | 220,97 | 0 |
| 2 | Tắt | 0 | 7,16 / 8,85 | 8,04 / 9,67 | 235,01 | 0 |
| 4 | Tắt | 0 | 12,77 / 15,95 | 14,52 / 17,54 | 251,75 | 0 |
| 1 | Bật | 189 | 4,07 / 6,78 | 4,63 / 7,29 | 180,44 | 0 |
| 2 | Bật | 185 | 8,03 / 15,07 | 8,95 / 16,50 | 198,47 | 0 |
| 4 | Bật | 171 | 14,09 / 20,60 | 15,78 / 26,12 | 223,97 | 0 |

### Câu trả lời đã có trong Redis

[Chi tiết từng lượt đo](../benchmarks/results/load-redis.json). Cả 1.200 truy vấn đều khớp khóa trong Redis. API gửi thẳng sự kiện `final`, nên TTFT bằng thời gian nhận câu trả lời hoàn chỉnh. Hai câu hỏi lặp nguyên văn, giữ nguyên phiên, tài liệu và lịch sử trống. Tỷ lệ khớp trong sử dụng thực tế phụ thuộc vào các yếu tố này.

| Đồng thời | Nạp PDF nền | Đang nạp | TTFT và hoàn chỉnh | Câu/giây | Lỗi |
|---:|:---:|---:|---:|---:|---:|
| 1 | Tắt | 0 | 1,89 / 2,44 | 452,62 | 0 |
| 2 | Tắt | 0 | 3,09 / 4,33 | 555,91 | 0 |
| 4 | Tắt | 0 | 6,24 / 9,69 | 516,65 | 0 |
| 1 | Bật | 191 | 1,92 / 3,12 | 404,35 | 0 |
| 2 | Bật | 191 | 3,63 / 6,11 | 439,54 | 0 |
| 4 | Bật | 182 | 7,10 / 16,00 | 478,31 | 0 |

## Cách đo

[Mã thử tải](../benchmarks/load.py) khởi động một tiến trình Uvicorn trên cổng loopback tạm, dùng thư mục riêng, bỏ qua cấu hình dự án và chỉ kết nối Redis khi bật `--redis`. Máy đo dùng Linux x86-64, AMD Ryzen 9 8945HX, 32 CPU logic, Python 3.12.16, Uvicorn 0.42.0, HTTPX 0.28.1 và Redis 8.12.2 trong Podman. Máy còn chạy tác vụ khác. Mỗi cấu hình đo một lần.

1. Tạo hai phiên qua API. Phiên đầu nạp tài liệu mẫu, chờ trạng thái `ready`, lần lượt hỏi về số ngày nghỉ phép và hạn đăng ký làm việc từ xa.
2. Chạy 1, 2 rồi 4 luồng yêu cầu bất đồng bộ dùng chung phiên hỏi đáp. Mỗi luồng gửi câu tiếp theo khi đọc xong phản hồi trước. Đây là tải vòng kín, mức cao nhất bằng giới hạn đồng thời mặc định. Phép thử không đo khả năng chịu lưu lượng vượt ngưỡng.
3. Lặp lại khi phiên thứ hai liên tục nạp, chờ hoàn tất rồi xóa tài liệu mẫu. Theo dõi trạng thái qua `GET /documents` mỗi 25 ms cộng thời gian mạng. Lượt hỏi bắt đầu khi quan sát được `processing`. Số câu trùng thời gian xử lý là ước lượng theo lần thăm dò.
4. Đo từ trước khi gửi `POST /ask` đến lúc HTTPX nhận được dòng NDJSON đầu tiên có nội dung trả lời (**TTFT**) và dòng `final` (**hoàn chỉnh**). Bỏ qua các dòng báo tiến độ. Với chế độ trích nguyên văn, TTFT phản ánh khi nào người đọc có phần văn bản đầu tiên. Giao diện trình duyệt và thời gian vẽ PDF nằm ngoài phép đo.
5. Kiểm tra trạng thái `answered`, chi tiết dự kiến (“12 ngày” hoặc “16:00”), số trích dẫn trong câu trả lời và nguồn chứa chi tiết đó trên đúng tài liệu, phiên bản, trang. Lỗi HTTP, luồng dang dở hoặc sai kiểm tra đều được đếm. Phân vị lấy trên các câu thành công theo thứ hạng làm tròn lên.

## Chạy lại

Từ thư mục gốc, dùng lệnh sau cho cấu hình CPU mặc định. Bỏ `--output` để in JSON ra màn hình.

```sh
mkdir -p .var
uv run --frozen python -m benchmarks.load --requests 200 --output .var/load.json
```

Để đo trường hợp khớp bộ nhớ đệm, dùng một Redis dành riêng cho thử nghiệm. Ví dụ dưới đây khởi động dịch vụ Redis trong [Compose](../docker-compose.yaml) của dự án.

```sh
docker compose --profile services up -d redis
VEGRAG_REDIS_URL=redis://127.0.0.1:6379/0 \
  uv run --frozen --extra cache python -m benchmarks.load --redis --output .var/load-redis.json
docker compose --profile services stop redis
```

Mã thử tải xóa hai phiên sau khi chạy. Nếu có lỗi trong các câu đo, chương trình ghi báo cáo rồi trả về mã thoát 1. Lỗi khởi động, nạp PDF hoặc kiểm tra Redis trong giai đoạn khởi động làm dừng phép đo.
