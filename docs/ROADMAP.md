# Lộ trình BIO MASTER

## Đã triển khai
- Ngân hàng câu hỏi trắc nghiệm, nhập JSON/CSV và xuất câu hỏi JSON.
- Tạo bài luyện tập, chấm điểm và lưu lịch sử.
- Danh sách câu hỏi ôn lại.
- Chỉnh sửa và xóa câu hỏi.
- Thống kê kết quả theo ngày và theo chương.
- Thư viện PDF/DOCX: trích xuất văn bản và lưu cục bộ.
- Tạo câu hỏi nháp từ tài liệu bằng Ollama cục bộ.
- Duyệt hoặc xóa câu hỏi nháp trước khi đưa vào ngân hàng.
- Tải bản sao lưu toàn bộ cơ sở dữ liệu SQLite.
- Khôi phục từ bản sao lưu SQLite hợp lệ; tự tạo bản sao dữ liệu hiện tại trước khi thay thế.

## Giới hạn hiện tại
- PDF scan hoặc tài liệu chỉ có hình ảnh chưa được OCR.
- Câu hỏi do AI tạo có thể sai; cần người học kiểm tra trước khi duyệt.
- Cần cài Ollama và tải model riêng trên máy sử dụng.
- Đã bổ sung đăng nhập bằng mật khẩu dùng chung, phiên đăng nhập có thời hạn và CSRF protection cho các yêu cầu thay đổi dữ liệu.
- Chế độ production bắt buộc cấu hình mật khẩu và khóa bí mật qua biến môi trường.
- Chưa có tài khoản riêng cho từng người dùng hoặc đồng bộ đám mây.
- Đã bổ sung WSGI entrypoint, cấu hình thư mục dữ liệu riêng qua BIO_MASTER_DATA_DIR, Dockerfile và endpoint health check.
- Chưa triển khai public; cần tài khoản máy chủ, ổ đĩa bền vững, HTTPS và cấu hình biến môi trường.

## Hướng phát triển tiếp
- OCR tài liệu scan.
- Bộ đề thi có thời gian và cấu hình số câu theo mức độ.
- Biểu đồ tiến bộ và phân tích chủ đề cần ôn.
- Tăng cường bảo mật cho trường hợp triển khai nhiều người dùng.
