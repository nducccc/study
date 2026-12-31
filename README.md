# BIO MASTER

Ứng dụng học tập Sinh học chạy cục bộ miễn phí bằng Python, Flask và SQLite.

## Tính năng
- Ngân hàng câu hỏi trắc nghiệm, thêm/sửa/xóa và tìm kiếm.
- Nhập câu hỏi JSON/CSV, xuất câu hỏi JSON và sao lưu toàn bộ cơ sở dữ liệu SQLite.
- Luyện tập ngẫu nhiên, chấm điểm và xem giải thích.
- Lịch sử làm bài, danh sách ôn lại và thống kê kết quả.
- Thư viện PDF/DOCX: trích xuất và lưu văn bản vào SQLite.
- Tạo câu hỏi nháp từ tài liệu bằng Ollama cục bộ, duyệt thủ công trước khi nhập ngân hàng.
- Giao diện tương thích máy tính và điện thoại.

## Chạy bằng Docker

Dùng image Python 3.12, mount một thư mục bền vững vào `/data`, rồi đặt:
- `BIO_MASTER_DATA_DIR=/data`
- `BIO_MASTER_ENV=production`
- `BIO_MASTER_PASSWORD` và `BIO_MASTER_SECRET` trong phần secrets của nền tảng.
- `BIO_MASTER_HTTPS=true` nếu nền tảng kết thúc HTTPS ở reverse proxy.

Container khởi động bằng Gunicorn qua `wsgi:application`. Endpoint kiểm tra sức khỏe là `/healthz`. Không triển khai với ổ đĩa tạm thời vì SQLite và khóa phiên phải tồn tại qua lần khởi động lại.

## Chạy ứng dụng
1. Cài Python 3.10+.
2. Tạo môi trường: `python -m venv .venv`
3. Windows: `.venv\\Scripts\\activate` ; macOS/Linux: `source .venv/bin/activate`
4. Cài thư viện: `pip install -r requirements.txt`
5. Chạy: `python app.py`
6. Mở http://127.0.0.1:5000

## Tạo câu hỏi bằng AI cục bộ

Cài Ollama từ https://ollama.com/download, mở Ollama và chạy `ollama pull qwen2.5:3b`. Trong BIO MASTER, nhập PDF/DOCX, mở tài liệu rồi chọn Tạo câu hỏi nháp. Kiểm tra từng câu trong mục Câu hỏi nháp trước khi duyệt. Ollama chạy trên máy của bạn, không cần API trả phí. Model cần dung lượng lưu trữ và RAM phù hợp. Nội dung tài liệu được gửi tới Ollama cục bộ tại `127.0.0.1:11434`.

## Chạy bằng máy chủ WSGI

Cài dependencies từ `requirements.txt`, sau đó chạy:
```bash
gunicorn wsgi:application
```
Có thể đặt `BIO_MASTER_DATA_DIR` thành thư mục lưu trữ bền vững để đặt SQLite và khóa phiên ngoài thư mục mã nguồn. Ví dụ trên máy chủ có ổ đĩa gắn tại `/var/data`, đặt `BIO_MASTER_DATA_DIR=/var/data`.

## Triển khai có bảo vệ mật khẩu

Khi chạy trên máy chủ, đặt các biến môi trường:
- `BIO_MASTER_ENV=production`
- `BIO_MASTER_PASSWORD`: mật khẩu truy cập ứng dụng dài và khó đoán.
- `BIO_MASTER_SECRET`: chuỗi bí mật ngẫu nhiên dùng để ký phiên đăng nhập.
- `BIO_MASTER_HTTPS=true` khi máy chủ phục vụ HTTPS.

Ứng dụng từ chối khởi động ở chế độ production nếu thiếu mật khẩu. Không đưa bí mật vào GitHub hoặc mã nguồn. Cần dùng ổ đĩa bền vững cho thư mục dữ liệu (mặc định `instance/`, hoặc `BIO_MASTER_DATA_DIR`). Nếu dùng nền tảng có hệ thống tệp tạm thời, dữ liệu SQLite có thể mất khi khởi động lại hoặc triển khai lại.

## Dữ liệu và giới hạn
Dữ liệu nằm trong `instance/bio_master.sqlite3`. Tài liệu PDF/DOCX được trích xuất văn bản và lưu cục bộ. PDF scan cần OCR và hiện chưa được hỗ trợ. Câu hỏi AI có thể sai và cần kiểm tra. Không công khai cổng ứng dụng ra Internet nếu chưa bổ sung xác thực và cấu hình bảo mật.

## Kiểm thử
`python -m unittest discover -s tests -v`

Xem thêm [lộ trình phát triển](docs/ROADMAP.md).
