# Độ trễ hỏi đáp và ảnh hưởng của việc nạp PDF

Ở mức bốn yêu cầu đồng thời, p95 để nhận câu trả lời hoàn chỉnh là **16,83 ms** khi chỉ hỏi và **25,23 ms** khi phiên khác liên tục nạp PDF. Cả hai lượt đều chạy BM25 và trích nguyên văn trên CPU, tắt bộ nhớ đệm câu trả lời. Tất cả 1.200 yêu cầu trong nhóm này đều trả đúng chi tiết và dẫn đúng trang của tài liệu mẫu.

Phép đo dùng [Sổ tay nhân viên](../data/handbook.pdf) dài hai trang với tám đoạn văn bản. Kết quả mô tả chi phí của một truy vấn ngắn qua HTTP trên cùng máy. Với PDF lớn, OCR, BGE-M3, reranker, Ollama hoặc máy chủ từ xa, cần đo lại trên cấu hình triển khai.

## Kết quả

Mỗi hàng gồm 200 câu hỏi, sau tám lượt khởi động cho mỗi cấu hình. Độ trễ tính bằng mili giây, ghi **p50 / p95**. Cột “Đang nạp” đếm số câu bắt đầu trong lúc phiên khác báo trạng thái `processing`. Các khoảng giữa hai lần nạp vẫn tính vào kết quả toàn hàng. Cột “Câu/giây” chỉ tính câu trả lời thành công.

### Tắt bộ nhớ đệm câu trả lời

[Chi tiết từng lượt đo](../benchmarks/results/load.json). Chỉ mục BM25 đã được khởi tạo.

| Đồng thời | Nạp PDF nền | Đang nạp | TTFT | Hoàn chỉnh | Câu/giây | Lỗi |
|---:|:---:|---:|---:|---:|---:|---:|
| 1 | Tắt | 0 | 3,28 / 3,45 | 3,74 / 3,93 | 250,99 | 0 |
| 2 | Tắt | 0 | 6,44 / 7,83 | 7,07 / 8,56 | 263,58 | 0 |
| 4 | Tắt | 0 | 12,08 / 15,11 | 13,36 / 16,83 | 272,44 | 0 |
| 1 | Bật | 192 | 3,82 / 5,74 | 4,30 / 6,11 | 197,69 | 0 |
| 2 | Bật | 180 | 6,92 / 9,40 | 7,77 / 10,34 | 231,41 | 0 |
| 4 | Bật | 174 | 13,08 / 23,69 | 14,83 / 25,23 | 238,34 | 0 |

### Câu trả lời đã có trong Redis

[Chi tiết từng lượt đo](../benchmarks/results/load-redis.json). Cả 1.200 truy vấn đều khớp khóa trong Redis. API gửi thẳng sự kiện `final`, nên TTFT bằng thời gian nhận câu trả lời hoàn chỉnh. Hai câu hỏi lặp nguyên văn, giữ nguyên phiên, tài liệu và lịch sử trống. Tỷ lệ khớp trong sử dụng thực tế phụ thuộc vào các yếu tố này.

| Đồng thời | Nạp PDF nền | Đang nạp | TTFT và hoàn chỉnh | Câu/giây | Lỗi |
|---:|:---:|---:|---:|---:|---:|
| 1 | Tắt | 0 | 1,74 / 1,96 | 502,40 | 0 |
| 2 | Tắt | 0 | 2,77 / 3,35 | 642,86 | 0 |
| 4 | Tắt | 0 | 5,19 / 6,50 | 711,50 | 0 |
| 1 | Bật | 194 | 1,98 / 2,93 | 373,60 | 0 |
| 2 | Bật | 191 | 3,46 / 5,12 | 471,92 | 0 |
| 4 | Bật | 183 | 7,18 / 12,27 | 483,13 | 0 |

## Đối chiếu với lần đo trước

Bảng dưới ghi p95 nhận câu trả lời hoàn chỉnh, đơn vị ms. Mỗi ô đọc theo thứ tự **lần trước → lần này**. Lần trước được lưu ở commit [`3b49fa13c927`](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/commit/3b49fa13c927d644deaaa1f82df044a475e0fac4). Có thể xem lại toàn bộ số liệu bằng `git show 3b49fa13c927:benchmarks/results/load.json` và `git show 3b49fa13c927:benchmarks/results/load-redis.json`.

| Bộ nhớ đệm câu trả lời | Nạp PDF nền | 1 yêu cầu | 2 đồng thời | 4 đồng thời |
|---|:---:|---:|---:|---:|
| Tắt | Tắt | 4,99 → 3,93 | 9,67 → 8,56 | 17,54 → 16,83 |
| Tắt | Bật | 7,29 → 6,11 | 16,50 → 10,34 | 26,12 → 25,23 |
| Khớp Redis | Tắt | 2,44 → 1,96 | 4,33 → 3,35 | 9,69 → 6,50 |
| Khớp Redis | Bật | 3,12 → 2,93 | 6,11 → 5,12 | 16,00 → 12,27 |

Hai lần dùng cùng mã thử tải, tệp PDF, phiên bản thư viện, ảnh Redis và số câu hỏi cho từng mức đồng thời. Lần đo mới diễn ra sau khi bổ sung kiểm tra bằng chứng trong cùng câu và kiểm tra lại quyền truy cập trước khi suy luận. Cả hai lần đều có 2.400/2.400 câu vượt qua kiểm tra câu trả lời và trích dẫn.

p95 nhận câu trả lời hoàn chỉnh thấp hơn ở cả 12 trường hợp trong lần đo mới. Tuy vậy, khi tắt Redis và nạp PDF nền với bốn yêu cầu đồng thời, p95 nhận phần văn bản đầu tiên tăng từ 20,60 lên 23,69 ms. Tải nền của máy và số câu trùng thời gian nạp PDF khác nhau giữa hai lần. Chưa thể quy chênh lệch độ trễ cho riêng các thay đổi trong mã.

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
