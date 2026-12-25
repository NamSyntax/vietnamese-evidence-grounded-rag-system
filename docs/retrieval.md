# Truy xuất bằng chứng tiếng Việt

[Thuật toán](../src/retrieval/search_engine.py) · [Mã thí nghiệm](../benchmarks/retrieval.py) · [Kết quả theo câu](../benchmarks/results/retrieval.csv) · [Dữ liệu đối chiếu](research-2026-12/experiment.md)

**Mặc định dùng BM25 trên CPU.** Nếu có GPU và thường hỏi những câu cần nhiều đoạn, thử `VEGRAG_MODE=hybrid` và `VEGRAG_RERANK=true`. Trên bốn PDF Công báo, cấu hình này tìm đủ nội dung tham chiếu trong tám đoạn cho 85/98 câu nhiều bước, so với 70/98 của BM25. Kết quả đo độ phủ văn bản. Muốn kết luận câu trả lời đúng, còn phải kiểm tra từng phát biểu và nguồn trích dẫn.

## Đường đi của một truy vấn

1. Ứng dụng xác thực phiên, cố định phiên bản các tài liệu được chọn và cấp danh sách đoạn hợp lệ. Bộ tìm kiếm chỉ trả đoạn từ danh sách này. Gọi trực tiếp `SearchEngine` cần cung cấp danh sách đã được kiểm tra quyền.
2. [Chỉ mục BM25](../src/retrieval/lexical.py) dùng NFC, chữ thường và dạng bỏ dấu kể cả Đ/đ. Từ giữ nguyên dấu cộng thêm trọng số 0,35. Mã văn bản, Điều và cặp Khoản–Điều nhận trọng số 3. Ví dụ, có thể tìm `khoan 2 dieu 12` hoặc `UBND`. Chỉ mục dùng k1 = 1,2 và b = 0,75. Tối đa bốn tập đoạn gần nhất được giữ trong RAM.
3. Khi bật [BGE-M3](https://huggingface.co/BAAI/bge-m3), [bộ mã hóa](../src/retrieval/neural.py) chạy một lần cho cả hai biểu diễn. Vector dense là CLS 1.024 chiều chuẩn hóa L2. Vector sparse lấy trọng số dương cao nhất cho từng mã token qua `sparse_linear.pt`, bỏ token đặc biệt. Tiêu đề được thêm vào đầu vào xếp hạng khi cần. Văn bản trích dẫn giữ nguyên. Đầu vào tối đa 1.024 token, kích thước lô mặc định 8.
4. [Qdrant](../src/retrieval/vectors.py) lưu vector có tên `dense` và `sparse`. Payload chỉ chứa mã không gian làm việc, phiên bản và mã đoạn. Cả hai nhánh lọc theo không gian làm việc và phiên bản. Với tập con, thêm bộ lọc ID khi số điểm vượt số đoạn được cấp. Máy chủ kiểm lại payload và đối chiếu số điểm với danh sách đoạn. Mọi lô ghi phải được xác nhận trước khi công bố phiên bản.
5. Lấy tối đa 50 ứng viên mỗi nhánh. `VEGRAG_FUSION=rrf` cộng 1/(60 + thứ hạng) từ các nhánh bắt đầu tại hạng 1. `weighted` chuẩn hóa min–max theo từng truy vấn rồi cộng theo trọng số BM25 0,3, dense 0,5 và sparse 0,2. Nhánh có toàn điểm bằng nhau cho mỗi ứng viên giá trị chuẩn hóa 1.
6. Nếu bật, [BGE reranker](https://huggingface.co/BAAI/bge-reranker-v2-m3) chấm tối đa 20 cặp câu hỏi–đoạn đầu tiên. Điểm được dùng để sắp xếp. Hệ thống loại bản trùng văn bản sau chuẩn hóa khoảng trắng trong cùng phiên bản và tiêu đề, giữ riêng các ngoại lệ, số liệu hoặc điều kiện khác nhau.
7. [Ứng dụng](../src/application/qa.py) có thể lấy bổ sung tối đa ba đoạn khi câu hỏi nhắc Điều, Khoản hoặc các đoạn đầu chưa đủ. Lượt này thử giải một tham chiếu Điều trong cùng tài liệu và phiên bản, sau đó lấy các đoạn kề. Mỗi đoạn vẫn giữ ID riêng và tọa độ PDF riêng để người đọc kiểm tra.

| `VEGRAG_MODE` | Nhánh sử dụng |
|---|---|
| `lexical` | BM25 tiếng Việt |
| `dense` | BGE-M3 dense |
| `sparse` | BGE-M3 sparse |
| `bge` | Dense và sparse |
| `dense_lexical` | Dense và BM25 |
| `hybrid` | Cả ba nhánh |

Chế độ neural cần gói `neural` và trọng số cục bộ. Khi dùng Qdrant nhúng, chỉ mở một tiến trình cho mỗi thư mục dữ liệu. Các luồng chia sẻ máy khách có khóa. Đặt `VEGRAG_QDRANT_URL` để dùng máy chủ riêng trên mạng tin cậy. Phép đo bên dưới dùng Qdrant nhúng. Khi đổi mô hình hay cách tạo chỉ mục, dùng thư mục dữ liệu và kho vector mới rồi nạp lại tài liệu. Kiểm tra số điểm chỉ phát hiện thiếu hoặc thừa điểm, không xác minh cùng phiên bản mô hình.

## Kết quả truy xuất

Dùng cùng [snapshot công khai](https://huggingface.co/datasets/NamSyntax/Vietnamese-Legal-QA-RAG/tree/c07a3f1f812738bcf40b7ad4d709be9d174b19f6) và các dòng `in_full=1` trong [đối chiếu ban đầu](research-2026-12/evidence.csv). Tập train có 420 câu. Loại 175 câu không có đáp án và bảy câu chưa căn được toàn bộ tham chiếu với PDF. Mẫu số còn 238, gồm 140 câu trực tiếp và 98 câu nhiều bước. Chỉ tra cứu trên bốn PDF Công báo có lớp chữ, tắt OCR.

Một câu đạt khi **mỗi** đoạn chuẩn có ít nhất 90% tập chuỗi năm từ liên tiếp xuất hiện trong hợp các đoạn lấy được. Phép đo giữ dấu, bỏ dấu câu, chuẩn hóa NFC, bỏ tiền tố đánh số đoạn và không tạo chuỗi từ bắc qua ranh giới giữa hai đoạn trả về. Thiếu một từ phủ định vẫn có thể đạt. Ngược lại, câu đã có đáp án ở một khoản vẫn có thể trượt khi tham chiếu kéo dài sang khoản khác.

| Trên 1.947 đoạn của v1 | Trực tiếp @8 | Nhiều bước @8 | Tổng @8 | 2.048 token |
|---|---:|---:|---:|---:|
| BM25 | 124 | 70 | 194 | 208 |
| Dense | 129 | 80 | 209 | 221 |
| Sparse | 126 | 79 | 205 | 214 |
| Dense + sparse | 128 | 81 | 209 | 219 |
| Dense + BM25 | 128 | 81 | 209 | 217 |
| Hybrid RRF | 128 | 83 | 211 | 217 |
| Hybrid weighted | 130 | 82 | 212 | 219 |
| Hybrid RRF + reranker | 130 | 85 | 215 | 219 |

Đo lại các cấu hình từ cùng danh sách ứng viên và điểm gốc. Cột @8 dùng tám đoạn đầu trước loại trùng. Cột cuối duyệt 20 đoạn đầu theo thứ hạng, thêm nguyên đoạn nếu còn đủ ngân sách, đếm bằng tokenizer BGE-M3 trên văn bản thuần. Ứng dụng thực tế còn tính chỉ dẫn, câu hỏi và siêu dữ liệu theo bộ sinh đang chạy. Bảng chưa áp dụng lượt bổ sung hay sinh câu trả lời.

- So với BM25, hybrid RRF khôi phục 19 câu và mất hai câu ở dòng 43 và 389. Reranker giúp thêm năm câu và làm mất một câu ở dòng 23 so với hybrid RRF.
- Khi giới hạn bằng token, dense đạt 221 câu, nhỉnh hơn hai câu so với hybrid có reranker. Chênh lệch nhỏ và thay đổi theo cách đóng gói.
- Trong phép thử riêng trên CPU, giữ ba đoạn đầu rồi ưu tiên hai đoạn kề trước khi cắt còn tám đoạn giúp BM25 đạt 204/238. Khôi phục 13 câu, mất ba dòng 43, 149 và 155. Phép thử luôn mở rộng, còn ứng dụng có điều kiện kích hoạt. Có thể chạy lại bằng `--lexical-only`.

### Ảnh hưởng của cách chia đoạn

| Cách chia | Số đoạn | Toàn kho | BM25 @8 | Dense @8 | Sparse @8 | Hybrid @8 | Hybrid @50 | Hybrid 2.048 token |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A · Mã cũ theo trang | 1.075 | 238 | 204 | 216 | 210 | 217 | 234 | 218 |
| C · Bỏ đầu trang và nối trang theo PDF | 1.119 | 238 | 214 | 221 | 222 | 229 | 236 | 229 |
| D · Thêm ranh giới Điều vào C | 1.153 | 237 | 211 | 218 | 218 | 225 | 232 | 225 |
| v1 · Giữ khoản, tiêu đề và vùng nguồn | 1.947 | 235 | 194 | 209 | 205 | 211 | 226 | 217 |

A, C và D lấy văn bản từ bộ chia tại `07ce38a`. Các nhánh dùng chung bộ truy xuất v1 và chỉ v1 có trường tiêu đề cấu trúc. C đạt kết quả cao nhất ở hybrid @8, tìm đủ thêm 20 câu và hụt hai câu so với v1. Cách chia mịn của v1 có lợi khi cần xác định vị trí từng khoản nhưng khiến tám đoạn bao phủ ít văn bản hơn. Ngay cả khi xét toàn kho, ba dòng 205, 223 và 287 trượt vì cách biểu diễn bảng hoặc chuỗi năm từ bắc qua ranh giới tiêu đề và khoản.

Hai luật và một tập train chưa đủ để suy rộng. Cần thử truy xuất trên đoạn dài rồi liên kết về từng vùng con trên một tập độc lập. Điểm số ở đây không đánh giá được khả năng từ chối, độ chính xác trích dẫn, OCR hay hiệu lực pháp luật.

### Thời gian trên máy thử

Đo tuần tự sau một truy vấn làm nóng, chưa tính đọc PDF, đọc SQLite của thư viện tài liệu, gọi HTTP hay sinh câu trả lời. Một lượt gồm 238 truy vấn cùng tập đoạn trong bộ nhớ.

| Cấu hình | Khởi tạo | Trung vị | P95 |
|---|---:|---:|---:|
| BM25, Ryzen 9 8945HX | 380,5 ms gồm truy vấn đầu | 2,0 ms | 2,6 ms |
| Hybrid + reranker, RTX 5070 Laptop | 13,4 s tạo chỉ mục gồm nạp encoder | 178,0 ms | 194,0 ms |

PyTorch cấp phát tối đa 2.232,5 MiB trên GPU, tính cả hai mô hình FP16. Lần làm nóng nạp reranker. Dùng Python 3.12, Qdrant cục bộ và các phiên bản trong `uv.lock`. Thời gian phụ thuộc phần cứng, bộ nhớ đệm tệp và tải hệ thống.

## Đối chiếu trực tiếp với bản tháng 4

[12 dòng kết quả](../benchmarks/results/retrieval-legacy.csv) dùng riêng hai tệp Công báo `33751` và `33754`. Lần này chạy cả chương trình cũ tại `07ce38a`, gồm Underthesea, mở rộng truy vấn, BGE, reranker và lọc đa dạng. Bản cũ tạo 532 đoạn, ghi đủ 532 điểm vào Qdrant trong bộ nhớ. Bản v1 tạo 958 đoạn, dùng Qdrant nhúng trên đĩa. Cùng trọng số BGE, bản cũ chạy trên máy có CUDA và bản v1 chạy bằng CPU. So sánh này tập trung vào chất lượng tìm lại văn bản, không so tốc độ.

Mỗi ô ghi **hạng đầu tiên tích lũy đủ 90% / độ phủ ở tám đoạn**. Nếu có nhiều tham chiếu, lấy tỷ lệ thấp nhất. Dấu — chỉ việc chưa chạm ngưỡng. Bốn câu có nhãn thiếu đáp án vẫn có văn bản làm cơ sở tạo câu hỏi. Độ phủ ở các dòng đó chỉ phản ánh mức độ tìm lại đoạn liên quan.

| Dòng | Có đáp án | Bản cũ | v1 BM25 | v1 hybrid + reranker |
|---:|:---:|---:|---:|---:|
| 1 | Có | 1 / 100,0% | — / 20,5% | — / 59,1% |
| 2 | Không | 1 / 100,0% | — / 55,9% | — / 56,7% |
| 3 | Có | 3 / 100,0% | 2 / 100,0% | 2 / 100,0% |
| 4 | Không | 4 / 100,0% | 3 / 100,0% | 5 / 100,0% |
| 5 | Có | 1 / 100,0% | 1 / 100,0% | 1 / 100,0% |
| 6 | Có | — / 41,7% | — / 41,7% | 3 / 100,0% |
| 7 | Có | 5 / 100,0% | 1 / 100,0% | 1 / 100,0% |
| 8 | Không | 1 / 100,0% | 1 / 100,0% | 1 / 100,0% |
| 10 | Có | 3 / 93,1% | 1 / 100,0% | 1 / 100,0% |
| 42 | Không | — / 1,5% | — / 3,0% | — / 7,6% |
| 49 | Có | 6 / 95,8% | 1 / 100,0% | 1 / 100,0% |
| 50 | Có | 3 / 100,0% | 4 / 100,0% | 3 / 100,0% |

Trong tám câu có đáp án, số câu đạt ngưỡng 90% lần lượt là **7, 6 và 7**. Nếu mỗi tham chiếu phải có nguyên văn sau chuẩn hóa trong một đoạn tìm thấy, số câu đạt là **5, 6 và 7**. Cột `*_exact` trong CSV ghi hạng đầu tiên thỏa điều kiện chặt này. Hạng 0 nghĩa là chưa đạt trong tám đoạn.

- **Dòng 49.** Bản cũ lấy phần nêu mốc 30 ngày ở hạng 1 và phần nêu điều kiện bắt đầu tính ở hạng 6. Cả hai chế độ v1 trả ngay ở hạng 1 một đoạn bao gồm cả hai phần, gắn với trang PDF 41–42 của [Công báo 1185–1186](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2020/11/32703/33751-1-20201185-118672-2020-qh14.pdf#page=41).
- **Dòng 1.** Bản v1 có reranker tìm đúng khoản định nghĩa giấy phép môi trường ở hạng 1, nhưng tham chiếu còn gồm cả phần về đăng ký môi trường. Mức phủ 59,1% cho thấy giới hạn khi dùng nguyên văn một đoạn dài để chấm bằng chứng cho một câu hỏi ngắn.

Mẫu nhỏ, chọn có chủ đích, bao gồm các ca đã biết. Không suy ra mức cải thiện chung từ 12 dòng này.

## Chạy lại

Từ thư mục gốc với `uv` và Git. Mã tái lập kiểm tra SHA-256 các tệp công khai. Thư mục tạm chứa các PDF và dữ liệu trung gian.

```bash
work=$(mktemp -d)
uv sync --locked --extra benchmark
PYTHONPATH=. .venv/bin/python benchmarks/retrieval.py "$work/corpus" --lexical-only
```

Để đối chiếu A, C, D, dùng môi trường Python tách biệt cho mã cũ.

```bash
git archive 07ce38a src | tar -x -C "$work"
uv venv --python 3.12 "$work/legacy-env"
uv pip install --python "$work/legacy-env/bin/python" pymupdf==1.27.2.2 \
  langchain-community==0.4.1 underthesea==9.2.11 underthesea-core==3.3.0 duckdb==2.0.1
PYTHONPATH="$work" "$work/legacy-env/bin/python" benchmarks/retrieval.py \
  "$work/corpus" "$work/splits.json" --prepare-legacy
```

Dùng các tệp của [BGE-M3 5617a9f](https://huggingface.co/BAAI/bge-m3/tree/5617a9f61b028005a4858fdac845db406aefb181) và [reranker 953dc6f](https://huggingface.co/BAAI/bge-reranker-v2-m3/tree/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e). Đổi `cuda` thành `cpu` nếu cần. Có thể thay `"$work/splits.json"` bằng `--v1-only` để bỏ qua bộ chia cũ.

```bash
uv sync --locked --extra neural --extra benchmark
export VEGRAG_MODEL_DIR="${VEGRAG_MODEL_DIR:-$work/models}"
.venv/bin/python scripts/fetch_models.py bge-m3 bge-reranker-v2-m3 --directory "$VEGRAG_MODEL_DIR"
OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=4 PYTHONPATH=. \
  .venv/bin/python -u benchmarks/retrieval.py "$work/corpus" "$work/splits.json" \
  --models "$VEGRAG_MODEL_DIR" --device cuda --output "$work/retrieval.csv"
```

Trong [CSV](../benchmarks/results/retrieval.csv), `question_id` là số dòng gốc bắt đầu từ 1, `arm` là cách chia và `pool` kiểm tra toàn kho. Giá trị 1 là đạt, 0 là trượt, ô trống là chưa đo. Chỉ chạy reranker cho v1. Sai khác làm tròn hoặc thứ tự khi đồng điểm có thể ảnh hưởng các trường hợp sát ngưỡng.

### Tái lập 12 truy vấn với chương trình cũ

Sau bước tải mô hình và dữ liệu bên trên, tạo tệp câu hỏi từ đủ 420 dòng Parquet. Tệp ví dụ ngắn đi kèm ứng dụng không chứa hết các dòng cần dùng. Lệnh dưới dựng môi trường theo khóa phụ thuộc gốc, chạy [bộ truy xuất cũ](../benchmarks/legacy.py) với Qdrant trong bộ nhớ rồi đối chiếu bằng môi trường v1. Chỉ giữ bảng số liệu khi công bố.

```bash
repo="$PWD"
mkdir -p "$work/old/BAAI"
git archive 07ce38a | tar -x -C "$work/old"
ln -s "$(realpath "$VEGRAG_MODEL_DIR/bge-m3")" "$work/old/BAAI/bge-m3"
ln -s "$(realpath "$VEGRAG_MODEL_DIR/bge-reranker-v2-m3")" "$work/old/BAAI/bge-reranker-v2-m3"
.venv/bin/python - "$work/corpus/data.parquet" > "$work/questions.jsonl" <<'PY'
import json
import sys

import duckdb

for row in duckdb.read_parquet(sys.argv[1]).fetchall():
    print(json.dumps({"question": row[0]}, ensure_ascii=False))
PY
(
  cd "$work/old"
  uv sync --frozen --python 3.12
  PYTHONPATH=. HF_HUB_OFFLINE=1 .venv/bin/python "$repo/benchmarks/legacy.py" \
    "$work/corpus" "$work/questions.jsonl" "$work/old.jsonl"
)
OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 PYTHONPATH=. \
  .venv/bin/python benchmarks/retrieval.py "$work/corpus" "$work/old.jsonl" \
  --compare-legacy --models "$VEGRAG_MODEL_DIR" --device cpu --output "$work/paired.csv"
```
