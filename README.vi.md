# Vietnamese Evidence-Grounded RAG System

[English](README.md) · [Tải v1.0.0](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/tag/v1.0.0) · [Video demo](docs/images/demo.webm) · [Giao diện điện thoại](docs/images/mobile.png) · [Đánh giá chất lượng](docs/evaluation.md)

**VietRAG** giúp bạn đặt câu hỏi bằng tiếng Việt trên nhiều tệp PDF lưu tại máy và đối chiếu câu trả lời với tài liệu gốc. Bấm vào một trích dẫn để xem các dòng được tô sáng, kể cả khi đoạn văn kéo dài qua hai trang.

Cấu hình mặc định chạy trên CPU, dùng BM25 để xếp hạng các đoạn văn và trích nguyên văn tài liệu. Sau khi cài đặt, bạn có thể dùng ngoại tuyến mà không cần khóa API hay máy chủ cơ sở dữ liệu riêng.

![Câu hỏi về nghỉ phép và đoạn trả lời được tô sáng trong sổ tay nhân viên](docs/images/demo.png)

## Cài đặt nhanh

Chọn một trong hai cách dưới đây. Các lệnh sử dụng shell trên Linux.

### Docker Compose

Ảnh container có sẵn giao diện web và dữ liệu OCR tiếng Việt để đọc bản quét. Lần dựng đầu tiên cần kết nối mạng.

```sh
git clone https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system.git
cd vietnamese-evidence-grounded-rag-system
docker compose up --build -d
```

Dùng `docker compose ps` để kiểm tra trạng thái và `docker compose down` để dừng ứng dụng. Dữ liệu vẫn được giữ trong volume. Xem [hướng dẫn chạy container](docs/containers.md) nếu dùng Podman hoặc muốn bật thêm dịch vụ.

### Python với giao diện dựng sẵn

Cài Python 3.12 và [uv](https://docs.astral.sh/uv/). Tải [vietrag.tar.gz](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/download/v1.0.0/vietrag.tar.gz) và [SHA256SUMS](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/download/v1.0.0/SHA256SUMS) vào cùng một thư mục. Mở terminal tại đó và chạy các lệnh sau.

```sh
sha256sum --check SHA256SUMS
mkdir vietrag-1.0.0
tar -xzf vietrag.tar.gz -C vietrag-1.0.0
cd vietrag-1.0.0
uv sync --locked --no-dev
.venv/bin/python main.py doctor
.venv/bin/python main.py serve
```

Nếu cần đọc bản quét, hãy [cài dữ liệu OCR tiếng Việt](docs/ingestion.md) và đặt `TESSDATA_PREFIX` trước khi khởi động máy chủ. Nếu dùng bản clone hoặc gói **Source code** của GitHub, bạn cần [dựng giao diện](#phát-triển-và-kiểm-thử).

## Kiểm tra một câu trả lời

Mở [VietRAG](http://127.0.0.1:8000), chọn **Thử tài liệu mẫu** rồi đặt câu hỏi sau.

> Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?

Bấm vào trích dẫn **1**. Đoạn được tô sáng trong sổ tay giả định nêu rõ **12 ngày làm việc có hưởng lương** và cách tính số ngày nghỉ trong năm đầu tiên.

### Thử bỏ trang chứa đáp án

1. Tải lên [across-pages.pdf](data/across-pages.pdf). Chỉ chọn tệp này và hỏi **Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?**
2. Mở trích dẫn **1**. Trang 1 nêu quy định giữ sách. Chọn **Trang 2** để xem thời hạn **48 giờ** và mốc bắt đầu tính.
3. Trong **Thư viện**, mở **Chi tiết → Thay tài liệu** và chọn [first-page.pdf](data/first-page.pdf). Đợi hệ thống lập chỉ mục xong rồi hỏi lại.
4. Khi thiếu trang thứ hai, ứng dụng báo **Chưa đủ căn cứ** và xóa trích dẫn của phiên bản trước.

Nếu đã cài bằng Python, bạn cũng có thể hỏi từ terminal thứ hai tại thư mục dự án. CLI kết nối đến máy chủ đang chạy và tự thu hồi phiên tạm sau khi nhận câu trả lời.

```sh
.venv/bin/python main.py ask "Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?" data/across-pages.pdf
```

## Cấu hình và dữ liệu

| Thành phần | Cách hoạt động |
|---|---|
| [Đọc PDF](docs/ingestion.md) | Mỗi đoạn văn, hàng trong bảng đơn giản và kết quả OCR đều gắn với vị trí trên trang. Bản thay thế chỉ có hiệu lực sau khi lập chỉ mục thành công. |
| [Truy xuất](docs/retrieval.md) | BM25 tìm trong các tài liệu đã chọn và hỗ trợ truy vấn không dấu. Có thể bật BGE-M3, kết hợp thứ hạng từ các kênh tìm kiếm và xếp hạng lại ngay trên máy. |
| [Trả lời](docs/models.md) | Chọn trích nguyên văn hoặc dùng Qwen qua Ollama để đề xuất câu trả lời kèm đoạn trích. Bộ kiểm tra đối chiếu từng ý với nguồn, số liệu, đơn vị và từ phủ định. |
| [API](docs/api.md) | Giao diện web và CLI dùng chung dịch vụ FastAPI. Mở [tài liệu API tương tác](http://127.0.0.1:8000/docs) khi máy chủ đang chạy. |

Mỗi thư mục dữ liệu chỉ dùng một tiến trình máy chủ trên máy tin cậy. Trình duyệt lưu token trong phiên của tab. Khi bạn đóng tab, tài liệu vẫn còn trên máy chủ cho đến khi phiên hết hạn, mặc định sau 24 giờ. Chọn **Xóa phiên làm việc** để thu hồi quyền truy cập ngay và bắt đầu dọn dữ liệu. Xem [kiến trúc và quyền riêng tư](docs/architecture.md) cùng [cấu hình mẫu](.env.example).

## Kết quả đánh giá

**Hãy mở nguồn trước khi sử dụng câu trả lời.** Trích dẫn có thể dẫn tới đúng trang nhưng bỏ sót điều kiện hoặc ngoại lệ. Với văn bản pháp luật, VietRAG không tự xác định hiệu lực của quy định.

| Phép thử | Kết quả | Phạm vi đo |
|---|---|---|
| [Độ phủ trang PDF](docs/ingestion.md) | 607/607 trang | Mỗi trang trong bảy PDF công khai có ít nhất một vùng dẫn nguồn. Chỉ số này chưa cho biết OCR đọc đúng bao nhiêu ký tự. |
| [Truy xuất](docs/retrieval.md) | BM25 194/238 · Hybrid có xếp hạng lại 215/238 | Độ phủ văn bản tham chiếu trong tám đoạn đầu. Một phương án chia đoạn khác đạt 229/238. |
| [Ngữ cảnh để trả lời](docs/audit.md) | 195/238 câu | Sau khi chọn ngữ cảnh, mỗi đoạn tham chiếu còn giữ ít nhất 90% số chuỗi năm từ liên tiếp lấy từ đúng PDF. |
| [Loại bỏ bằng chứng](docs/evaluation.md) | 7/24 trả lời đúng · 19/24 từ chối đúng · 5/24 đúng cả hai lượt | Mỗi câu hỏi tổng hợp được thử với đoạn chứa đáp án và đoạn gây nhiễu, sau đó chỉ giữ đoạn gây nhiễu. Kết quả được chấm tự động, chưa có người chấm độc lập. |

| Phép đo thời gian phản hồi | p95 toàn câu | Điều kiện |
|---|---|---|
| [CPU qua HTTP](docs/performance.md) | 16,83 ms | Bốn yêu cầu đồng thời, chỉ mục đã sẵn sàng, tắt Redis và không nạp PDF nền. |
| [BGE và Qwen2.5 7B](docs/models.md) | 1,95 giây khi hỏi tuần tự · 4,81 giây với bốn yêu cầu đồng thời | Dùng FastAPI TestClient trên laptop có GPU 8 GiB, mỗi cấu hình tám lượt hỏi. |

Cả hai phép đo dùng sổ tay mẫu dài hai trang. Thời gian phản hồi có thể thay đổi theo phần cứng và kích thước tài liệu.

## Phát triển và kiểm thử

Với bản clone, dùng Python 3.12, uv và Node.js từ 24.15 trở lên. Dựng giao diện trước khi khởi động máy chủ.

```sh
uv sync --locked --extra vector --extra cache
(cd frontend && npm ci && npm run build)
.venv/bin/python main.py serve
```

Mở terminal thứ hai tại thư mục dự án để chạy kiểm thử.

```sh
.venv/bin/ruff check src tests scripts benchmarks main.py
.venv/bin/mypy src main.py
.venv/bin/python -m pytest -q
(cd frontend && npm test && npx playwright install chromium && npm run test:e2e)
```

Một số kiểm thử tích hợp cần [Redis và Qdrant](docs/containers.md), [dữ liệu OCR](docs/ingestion.md), [trọng số mô hình](docs/models.md) hoặc [bộ tài liệu công khai](docs/audit.md). Xem thêm [nghiên cứu trước v1](docs/research-2026-12/README.md), [hướng dẫn nâng cấp](docs/architecture.md#upgrading-from-07ce38a) và [nhật ký thay đổi](CHANGELOG.md).

## Giấy phép

Mã nguồn dự án sử dụng giấy phép [Apache-2.0](LICENSE). Trước khi triển khai hoặc phân phối lại, hãy xem [điều khoản của các thành phần bên thứ ba](docs/third-party.md), đặc biệt là PyMuPDF.
