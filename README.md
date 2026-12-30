# BIO MASTER

Ứng dụng học tập Sinh học chạy cục bộ miễn phí bằng Python, Flask và SQLite.

## Chạy ứng dụng

1. Cài Python 3.10+.
2. `python -m venv .venv`
3. Windows: `.venv\\Scripts\\activate` | macOS/Linux: `source .venv/bin/activate`
4. `pip install -r requirements.txt`
5. `python app.py`
6. Mở http://127.0.0.1:5000

## Tính năng nền tảng

Ngân hàng câu hỏi, luyện tập ngẫu nhiên, chấm điểm, giải thích, lịch sử, danh sách câu hỏi ôn lại, nhập JSON/CSV và xuất bản sao lưu JSON.

Dữ liệu được lưu cục bộ trong `instance/bio_master.sqlite3`. Bản nền tảng chưa tự tạo câu hỏi AI từ tài liệu PDF/DOCX; phần đọc tài liệu sẽ được triển khai ở giai đoạn tiếp theo.

Chạy kiểm thử bằng `python -m unittest discover -s tests -v`.
