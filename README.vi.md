# Vietnamese Evidence-Grounded RAG System

**VietRAG** giúp bạn tra cứu PDF tiếng Việt trên máy cá nhân. Chọn một hoặc nhiều tài liệu, đặt câu hỏi rồi bấm vào trích dẫn để xem các dòng được tô sáng trong PDF. Một trích dẫn có thể chứa cả điều kiện ở cuối trang trước và con số ở đầu trang sau.

[English](README.md) · [Tải v1.0.0](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/tag/v1.0.0) · [Xem demo 21 giây](docs/images/demo.webm) · [Giao diện điện thoại](docs/images/mobile.png) · [Kết quả kiểm định](docs/evaluation.md)

![Mở trích dẫn bên cạnh câu trả lời trong VietRAG](docs/images/demo.png)

## Dùng thử

Cách nhanh nhất để có cả OCR tiếng Việt là dùng Docker Compose.

```sh
git clone https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system.git
cd vietnamese-evidence-grounded-rag-system
docker compose up --build -d
```

Mở [ứng dụng trên máy](http://127.0.0.1:8000), chọn **Thử tài liệu mẫu** và hỏi **Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?** Bấm **[1]** để xem quy định “12 ngày” trong sổ tay giả định.

Mặc định ứng dụng dùng BM25 trên CPU và trích nguyên văn. Lần dựng đầu cần mạng để tải phụ thuộc. Sau đó có thể dùng ngoại tuyến, không cần khóa API, GPU hoặc máy chủ cơ sở dữ liệu riêng. [Hướng dẫn Compose và Podman](docs/containers.md)

### Cài trực tiếp

Dùng Python 3.12 và [uv](https://docs.astral.sh/uv/). Gói `vietrag.tar.gz` đính kèm bản phát hành đã có giao diện dựng sẵn. Giải nén vào thư mục trống và mở terminal tại đó. Với bản clone hoặc gói mã nguồn tự động của GitHub, cài Node.js 24.15 trở lên và chạy `(cd frontend && npm ci && npm run build)` trước.

```sh
uv sync --locked --no-dev
.venv/bin/python main.py doctor
.venv/bin/python main.py serve
```

Các lệnh trên dùng shell Linux. Để đọc bản scan, [cài gói OCR](docs/ingestion.md) và đặt `TESSDATA_PREFIX` trước khi khởi động. Để dùng BGE-M3, reranker hoặc Qwen qua Ollama, xem [cấu hình mô hình](docs/models.md) và [.env.example](.env.example).

## Kiểm tra câu hỏi cần hai trang

1. Tải lên [thông báo thư viện](data/across-pages.pdf). Hỏi **Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?**
2. Mở trích dẫn. Trang 1 nêu quy định. Trang 2 ghi **48 giờ** và mốc bắt đầu tính.
3. Chọn **Thay tài liệu**, dùng [bản chỉ có trang đầu](data/first-page.pdf) rồi hỏi lại. Ứng dụng sẽ báo chưa đủ căn cứ.
4. Xóa tệp. Đường dẫn tới phiên bản cũ không còn trả về PDF.

Để hỏi từ terminal thứ hai, chạy `.venv/bin/python main.py ask "Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?" data/across-pages.pdf`. CLI tự thu hồi phiên tạm sau khi trả lời. [API tương tác](http://127.0.0.1:8000/docs) · [Ví dụ API](docs/api.md)

## Kiến trúc và dữ liệu cá nhân

- Bộ đọc giữ số trang, nhãn trang in nếu nhận diện được, vùng tọa độ và nguồn OCR. Khi thay tài liệu, hệ thống chỉ công bố bản mới sau khi hoàn tất lập chỉ mục.
- BM25 hỗ trợ tìm không dấu và mã văn bản. Có thể bật thêm vector dense, sparse, kết hợp thứ hạng và reranker. Mỗi câu hỏi chỉ tìm trong các phiên bản được chọn.
- Chế độ Qwen kiểm tra mã nguồn, đoạn trích và một số ràng buộc về số liệu, đơn vị và phủ định. Giao diện phân biệt câu trả lời một phần, nguồn mâu thuẫn, thiếu căn cứ và cần hỏi rõ hơn. **Trích dẫn hợp lệ vẫn có thể dẫn tới đoạn không đủ chứng minh kết luận.**
- Một máy chủ quản lý thư mục PDF và SQLite. Trình duyệt giữ token trong phiên của tab. Đóng tab không tự xóa tệp trên máy chủ. Phiên mặc định hết hạn sau 24 giờ. Chọn **Xóa phiên làm việc** để thu hồi quyền và bắt đầu dọn dữ liệu. Chỉ triển khai trên máy tin cậy. [Kiến trúc, quyền riêng tư và cách nâng cấp](docs/architecture.md)

## Kết quả và giới hạn

| Phép thử | Kết quả | Diễn giải |
|---|---|---|
| [Đọc PDF](docs/ingestion.md) | 607/607 trang có vùng dẫn nguồn | Bảy PDF công khai. Chưa suy ra độ chính xác của từng ký tự. |
| [Truy xuất](docs/retrieval.md) | BM25 194/238, hybrid kèm reranker 215/238 | Độ phủ văn bản ở tám đoạn đầu. Một cách chia khác đạt 229/238. |
| [Đóng gói ngữ cảnh](docs/audit.md) | 195/238 câu đủ nguồn theo ngưỡng 90% | Yêu cầu từng tham chiếu phải khớp trong đúng PDF. |
| [24 cặp khó độc lập](docs/evaluation.md) | 7/24 đạt khi có nguồn, 19/24 từ chối đúng, 5/24 đúng cả cặp | Đo bằng chuỗi đáp án và trích dẫn trên dữ liệu tổng hợp. Chưa có người chấm độc lập. |
| [Tải HTTP](docs/performance.md) | p95 16,83 ms với 4 yêu cầu đồng thời | CPU đã khởi động, tài liệu mẫu 2 trang, tắt Redis, không nạp tệp nền. |
| [Suy luận trên GPU](docs/models.md) | p95 1,95 giây khi hỏi tuần tự, 4,81 giây khi 4 yêu cầu đồng thời | BGE, reranker và Qwen2.5 7B trên laptop GPU 8 GiB. Mỗi cấu hình 8 lượt hỏi. |

Với câu hỏi diễn đạt khác tài liệu, nhiều ngoại lệ hoặc hai quy định gần giống nhau, hệ thống còn có thể từ chối nhầm hoặc chọn sai đoạn. Hãy đối chiếu bản gốc trước khi dùng kết quả. Văn bản pháp luật được dùng để thử nghiệm. VietRAG không tự xác định hiệu lực pháp lý.

[Kiểm thử và phát triển](README.md#develop-and-verify) · [Nghiên cứu trước v1](docs/research-2026-12/README.md) · [Nhật ký thay đổi](CHANGELOG.md) · [Apache-2.0](LICENSE) · [Giấy phép thành phần bên thứ ba](docs/third-party.md)
