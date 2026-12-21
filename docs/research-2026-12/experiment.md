# Thí nghiệm với bảy PDF và 420 câu hỏi tiếng Việt

[Trở về báo cáo](README.md) · [Mã tái lập](reproduce.py) · [Kết quả từng câu có đáp án](evidence.csv)

**Câu hỏi thực nghiệm.** Với cùng bộ xếp hạng đơn giản và cùng số ký tự được đọc, việc giữ câu văn qua ranh giới trang giúp tìm lại đầy đủ văn bản tham chiếu đến mức nào? Tách theo Điều có đóng góp thêm không?

## 1. Nguồn và phạm vi

Mốc mã nguồn `07ce38ad4535462b8dfb78f4752123343bacc4d1`. Đọc đủ bảng `train` của [NamSyntax/Vietnamese-Legal-QA-RAG ở phiên bản c07a3f1f](https://huggingface.co/datasets/NamSyntax/Vietnamese-Legal-QA-RAG/tree/c07a3f1f812738bcf40b7ad4d709be9d174b19f6). Số dòng trong báo cáo bắt đầu từ 1. Không huấn luyện mô hình trên bảng này.

Kho mã không ghi lại PDF của lần đánh giá cũ. Tôi chọn hai luật theo nội dung câu hỏi, lấy bản công bố năm 2020 để thử phần mềm. Đây là tập đối chiếu được dựng lại. Thử nghiệm không xác định hiệu lực pháp luật hiện nay. Mỗi tệp đều có URL và SHA-256 trong [mã tái lập](reproduce.py).

| Bản công khai | Trang PDF | Trang tạo được đoạn | Số đoạn | Dài hơn 1.000 ký tự | Chứa đầu trang Công báo |
|---|---:|---:|---:|---:|---:|
| [72/2020/QH14, bản ký](https://datafiles.chinhphu.vn/cpp/files/vbpq/2021/02/72.signed.pdf) | 134 | 1 | 1 | 0 | 0 |
| [59/2020/QH14, phần đầu](https://datafiles.chinhphu.vn/cpp/files/vbpq/2020/07/59.signed.pdf) | 70 | 1 | 1 | 0 | 0 |
| [59/2020/QH14, phần tiếp](https://datafiles.chinhphu.vn/cpp/files/vbpq/2020/07/59tiep.pdf) | 71 | 0 | 0 | 0 | 0 |
| [Công báo 713–714](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2020/6/31674/31830-1-2020713-71459-2020-qh14.pdf) | 94 | 93 | 301 | 44 | 97 |
| [Công báo 715–716](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2020/6/31674/31833-1-2020715-71659-2020-qh14.pdf) | 74 | 74 | 242 | 33 | 80 |
| [Công báo 1185–1186](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2020/11/32703/33751-1-20201185-118672-2020-qh14.pdf) | 94 | 93 | 289 | 73 | 114 |
| [Công báo 1187–1188](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2020/11/32703/33754-1-20201187-118872-2020-qh14.pdf) | 70 | 70 | 243 | 57 | 89 |

Kết quả từ chính `PDFIngestionPipeline().process_pdf()`, gồm PyMuPDF, LangChain và Underthesea thật, chưa ghi vào Qdrant. Ba tệp trên Cổng Chính phủ chỉ trả hai đoạn dài 148 và 146 ký tự, đều là thông tin chữ ký. Ảnh trang vẫn có nội dung luật. Trên bốn PDF Công báo, 207/1.075 đoạn (19,3%) vượt giới hạn, dài nhất 2.236 ký tự. Có 380 đoạn chứa chuỗi `CÔNG BÁO/`, kể cả phần bị lặp do chồng lấn. Một trang có thể tạo nhiều đoạn chứa cùng đầu trang.

## 2. Định nghĩa phép đo

1. Giữ 245 câu có đáp án theo nhãn gốc. Chuẩn hoá NFC, không phân biệt hoa thường, bỏ tiền tố dạng `[Chunk 137]:`, tách theo biểu thức `\w+`, giữ dấu tiếng Việt. Đối chiếu với văn bản ghép trong từng PDF Công báo, loại dòng chỉ có số và dòng đầu trang theo mẫu. Phép loại dòng này dành riêng cho thí nghiệm, có thể làm mất số liệu nếu áp dụng vào bảng.
2. Có 238 câu mà **tất cả** đoạn tham chiếu đều khớp nguyên văn sau chuẩn hoá, gồm 140 factoid và 98 multi-hop. Bảy dòng chưa khớp là 11, 37, 113, 195, 263, 327, 347. Chưa quy chúng thành lỗi hệ thống. Không dùng 175 câu thiếu đáp án để tính tỷ lệ tìm đủ bằng chứng.
3. Gộp bốn PDF Công báo thành một kho tìm kiếm, giữ ranh giới từng file. Tất cả cấu hình dùng BM25 với `k1 = 1.2` và `b = 0.75`, mỗi từ truy vấn tính một lần, giữ từ dừng, xếp theo điểm giảm dần. Dùng văn bản gốc đã làm sạch, không tách từ bằng dấu gạch dưới để tính điểm BM25. Lấy lần lượt cho đến khi đủ ngân sách ký tự, cắt phần cuối của đoạn cuối cùng. Không giới hạn số đoạn. Đây là đối chứng tách riêng cách chia văn bản, khác đường truy xuất BGE-M3 và cách đóng gói của API.
4. **Khớp nguyên đoạn** đòi hỏi mỗi đoạn chuẩn xuất hiện trọn trong ít nhất một đoạn đã lấy. Nhiều đoạn chuẩn có thể nằm ở các vị trí khác nhau. **Khớp nới lỏng** cho phép ghép nhiều đoạn, yêu cầu với từng đoạn chuẩn phải tìm lại được ít nhất 90% tập các chuỗi gồm 5 đơn vị liên tiếp sau chuẩn hoá. Không nối các chuỗi qua hai đoạn trả về khi sinh bộ 5 đơn vị. Ngưỡng chỉ để kiểm tra độ nhạy. Thiếu một từ phủ định hoặc một con số vẫn có thể đạt.
5. Đếm số câu đạt, mẫu số cố định 238. Cột “toàn kho” đo khả năng chứa đủ nguyên đoạn trước xếp hạng. Các cột còn lại đo sau xếp hạng và đóng gói.

| Cấu hình | Số đoạn | Toàn kho | 4.000 ký tự | 6.000 | 8.000 | 6.000 nới lỏng |
|---|---:|---:|---:|---:|---:|---:|
| A · Đoạn do ứng dụng tạo hiện nay | 1.075 | 205 | 174 | 180 | 187 | 200 |
| B · Làm sạch đầu trang, vẫn chia từng trang | 1.051 | 207 | 175 | 183 | 188 | 203 |
| C · Như B, nối trang trong từng PDF trước khi chia | 1.119 | 228 | 192 | 202 | 208 | 209 |
| D · Như C, tách thêm ở đầu Điều trước khi chia | 1.153 | 226 | 196 | 202 | 206 | 209 |
| E · Như D, thêm dòng tiêu đề Điều vào chỉ mục các đoạn tiếp theo | 1.153 | 226 | 195 | 200 | 207 | 208 |

B–E dùng lại hàm chia của repo trên các đơn vị đầu vào tương ứng. Cấu hình D nhận diện 389 dòng bắt đầu bằng Điều kèm số và dấu chấm. E chỉ thêm dòng đầu tiêu đề để tính điểm, không thêm vào bằng chứng. Với tiêu đề xuống dòng, đây chỉ là phép thử gần đúng. Chưa có mô hình nào phán xét đúng sai về ngữ nghĩa trong thí nghiệm.

## 3. Chênh lệch đến từ đâu?

| Nhóm ở 6.000 ký tự | Số câu | A | B | C | D | E |
|---|---:|---:|---:|---:|---:|---:|
| Factoid | 140 | 124 | 126 | 129 | 129 | 127 |
| Multi-hop | 98 | 56 | 57 | 73 | 73 | 73 |
| Có đoạn chuẩn vắt qua trang | 26 | 0 | 0 | 21 | 20 | 19 |
| Mỗi đoạn chuẩn nằm gọn trên một trang | 212 | 180 | 183 | 181 | 182 | 181 |

Hai hàng đầu phân theo loại câu. Hai hàng sau phân cùng 238 câu theo vị trí bằng chứng.

- **A → C.** Có 28 câu chuyển từ trượt sang đạt, 6 câu đi theo chiều ngược lại. Lợi ích ròng 22 câu gồm 21 ở nhóm qua trang và 1 ở nhóm còn lại. Sáu ca giảm cần xem trước khi thay cách chia là 43, 50, 247, 257, 269, 407.
- **Phép đo có thiên lệch cấu trúc.** Với cách khớp nguyên đoạn, A bắt buộc trượt nếu một đoạn chuẩn xuyên trang. Khi cho ghép bằng chứng, A → C vẫn tăng từ 17 lên 25 trên 26 câu đó và từ 183 lên 184 trên 212 câu còn lại. Toàn bộ mức tăng thu hẹp từ 9,24 xuống 3,78 điểm phần trăm.
- **C → D.** Sáu câu cải thiện, sáu câu giảm, 196 câu cùng đạt, 30 câu cùng trượt. D nhỉnh hơn C ở 4.000 ký tự, C nhỉnh hơn D ở 8.000. Chưa thấy lợi ích xếp hạng ổn định của riêng việc tách Điều. Nhãn Điều/Khoản vẫn có giá trị khi hiển thị và kiểm tra nguồn.
- **Ví dụ dòng 49.** Phần xác định mốc bắt đầu tính thời hạn nằm cuối trang PDF 41, còn các trường hợp cụ thể nằm trang 42 của [Công báo 1185–1186](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2020/11/32703/33751-1-20201185-118672-2020-qh14.pdf#page=41). A trượt phép khớp nguyên đoạn nhưng đạt phép nới lỏng. C đạt cả hai. Phải chấm câu trả lời xem có giữ cả mốc thời gian lẫn đúng đối tượng áp dụng.

**Giới hạn.** Tập chọn phụ thuộc vào khả năng khớp chữ, chỉ gồm hai luật, nhiều câu chia sẻ cùng cấu trúc, có thể có đoạn chuẩn dài hơn phần thực sự cần. Ưu thế trên hai luật này chưa đủ để suy rộng sang tài liệu khác. Các cấu hình khác nhau về số đoạn và mức chồng lấn. Cùng số ký tự cũng chưa đảm bảo cùng số token. Đây là thí nghiệm khám phá, chưa có tập kiểm định độc lập. Không dùng kết quả này như điểm đúng câu trả lời, tỷ lệ chống bịa hay mức tăng của hệ BGE + Qwen.

## 4. Chạy lại

Từ thư mục gốc của repo với mã ứng dụng ở mốc nêu trên và thư mục nghiên cứu này, dùng Python 3.12 trong môi trường tạm. Lần đầu tải bộ câu hỏi và bảy PDF công khai, những lần sau dùng tệp có sẵn nếu mã kiểm tra trùng. Không cần mô hình lớn, kho vector, GPU hay khóa API.

```bash
workdir=$(mktemp -d)
python3.12 -m venv "$workdir/venv"
"$workdir/venv/bin/python" -m pip install pymupdf==1.27.2.2 langchain-community==0.4.1 underthesea==9.2.11 underthesea-core==3.3.0 duckdb==2.0.1
git archive 07ce38a src | tar -x -C "$workdir"
PYTHONPATH="$workdir" "$workdir/venv/bin/python" docs/research-2026-12/reproduce.py "$workdir/inputs" "$workdir/evidence.csv"
cmp docs/research-2026-12/evidence.csv "$workdir/evidence.csv"
```

Trong [CSV](evidence.csv), `row_1based` liên kết với dòng gốc, `n_contexts` đếm số đoạn chuẩn, `in_full` và `in_pages` kiểm tra đủ đoạn trong toàn văn và trong từng trang. Hậu tố `_pool` chỉ toàn kho, `_4000`, `_6000`, `_8000` chỉ ngân sách và `_relaxed` dùng phép nới lỏng ở 6.000 ký tự. Giá trị 1 là đạt, 0 là trượt, ô trống là không đánh giá.
