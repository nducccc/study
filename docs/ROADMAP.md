# Lộ trình BIO MASTER

## Đã triển khai trong nền tảng
- Ngân hàng câu hỏi trắc nghiệm, nhập JSON/CSV.
- Tạo bài luyện tập, chấm điểm và lưu lịch sử.
- Danh sách câu hỏi ôn lại.
- Chỉnh sửa và xóa câu hỏi.
- Thống kê kết quả theo ngày và theo chương.
- Thư viện PDF/DOCX: trích xuất văn bản và lưu cục bộ.

## Giới hạn hiện tại
- PDF scan hoặc tài liệu chỉ có hình ảnh chưa được OCR.
- Tài liệu được trích xuất thành văn bản; hệ thống chưa tự sinh câu hỏi bằng AI.
- Chưa có tài khoản nhiều người dùng hoặc đồng bộ đám mây.
- Ứng dụng mặc định chỉ lắng nghe trên localhost.

## Hướng phát triển tiếp
- OCR tài liệu scan.
- Tạo bản nháp câu hỏi từ văn bản bằng mô hình AI chạy cục bộ, có bước người dùng duyệt trước khi nhập ngân hàng.
- Bộ đề thi có thời gian, cấu hình số câu theo mức độ và chương.
- Biểu đồ tiến bộ, phân tích chủ đề cần ôn.
- Sao lưu và khôi phục toàn bộ dữ liệu SQLite.
