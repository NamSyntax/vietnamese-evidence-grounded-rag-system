# Chạy cục bộ bằng Compose

## Mở ứng dụng

Từ thư mục gốc, dùng Docker Compose hoặc thay `docker compose` bằng `podman compose` nếu máy có Podman và trình hỗ trợ Compose.

```sh
docker compose up --build -d
docker compose ps
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Mở [giao diện](http://127.0.0.1:8000), tạo phiên và thử sổ tay mẫu. Nếu cổng 8000 đang bận, đặt `export VEGRAG_PORT=8080` trước khi chạy và dùng cổng mới trong URL.

[Dockerfile](../Dockerfile) dựng giao diện bằng Node và `npm ci`, cài thư viện Python theo `uv.lock` rồi tải [dữ liệu OCR tiếng Việt đã kiểm tra SHA-256](ingestion.md). Cần mạng khi dựng lần đầu. Ảnh chạy gồm ứng dụng, giao diện tĩnh, sổ tay mẫu và OCR. Mặc định dùng BM25 và câu trả lời trích xuất, chạy được trên CPU khi ngoại tuyến.

[Compose](../docker-compose.yaml) dùng một tiến trình máy chủ cho mỗi kho dữ liệu. Ứng dụng chạy với UID 10001, hệ thống tệp gốc chỉ đọc, thư mục tạm dùng bộ nhớ. Volume `evidence` chứa PDF và cơ sở dữ liệu tại `/var/lib/vegrag`. Biến `VEGRAG_OCR`, `VEGRAG_INGEST_TIMEOUT` và `VEGRAG_SESSION_TTL_HOURS` có thể truyền từ môi trường trước khi tạo container.

```sh
docker compose logs --tail 80 app
docker compose --profile services down
```

Lệnh dừng trên giữ lại các volume. Sao lưu kho dữ liệu khi máy chủ đã dừng. Chỉ chạy cấu hình này trên máy tin cậy. Các cổng công bố đều gắn với `127.0.0.1`. Redis và Qdrant ở cấu hình thử nghiệm không có mật khẩu.

## Dùng thêm Redis hoặc Qdrant

Bật Redis cho ứng dụng trong container bằng các lệnh sau. Địa chỉ `redis` là tên dịch vụ trên mạng nội bộ của Compose.

```sh
export VEGRAG_REDIS_URL=redis://redis:6379/0
docker compose --profile services up --build -d redis app
```

Redis dùng tối đa 128 MiB cho bộ nhớ đệm, loại dần khóa ít được sử dụng và tắt ghi dữ liệu lâu dài. Để tắt bộ nhớ đệm, bỏ biến `VEGRAG_REDIS_URL` rồi tạo lại container ứng dụng.

Nếu chạy [truy xuất neural](retrieval.md) bằng Python trên máy chủ, có thể dùng riêng các dịch vụ phụ trợ. Chuẩn bị trọng số theo hướng dẫn truy xuất và chọn thư mục dữ liệu riêng. Ảnh ứng dụng mặc định không chứa PyTorch hoặc trọng số BGE.

```sh
docker compose --profile services up -d redis qdrant
export VEGRAG_REDIS_URL=redis://127.0.0.1:6379/0
export VEGRAG_QDRANT_URL=http://127.0.0.1:6333
export VEGRAG_DATA_DIR="$PWD/.var/neural"
export VEGRAG_MODE=hybrid
uv run --extra neural --extra cache uvicorn src.api.main:app --host 127.0.0.1 --port 8001
```

Qdrant lưu chỉ mục trong volume `vectors`. Sao lưu hoặc đổi kho vector cùng với thư mục dữ liệu tương ứng. Khởi động Qdrant riêng không làm thay đổi chế độ tìm kiếm của container ứng dụng.

## Kiểm tra tích hợp

Sau khi cả hai dịch vụ phụ trợ sẵn sàng, chạy trên máy chủ. Các bài kiểm thử tạo collection riêng và khóa theo phiên ngẫu nhiên, sau đó xóa dữ liệu thử của chính chúng.

```sh
export VEGRAG_TEST_QDRANT_URL=http://127.0.0.1:6333
export VEGRAG_TEST_REDIS_URL=redis://127.0.0.1:6379/0
uv run --extra vector --extra cache python -m pytest -q tests/test_services.py
```

Đã thử với Podman 5.8.9 không cần quyền root và podman-compose 1.6.0 trên Linux x86-64. Kiểm tra thực tế gồm tải giao diện, tạo phiên, đọc sổ tay, OCR trang ảnh, mở lại PDF và đọc hai tài liệu cũ sau khi thay container. Hai bài kiểm thử dịch vụ kiểm tra thay thế vector, lọc phiên bản, xóa theo phạm vi, thời gian sống của bộ nhớ đệm và cách ly phiên.
