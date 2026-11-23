# Kiểm chứng 2026-10-30
9/9 unittest PASS trên laptop: chuyến tự động 2 trạm; tạm dừng khi AI đang bận và bỏ kết quả cũ; đổi tư thế sau xác nhận dừng; hủy và về; timeout dừng; lỗi không bị xóa bằng nút tạm dừng; lịch không lặp slot sau restart; chụp một ảnh không chuyển góc; HTTP server + Pi mô phỏng tự gửi 2 ảnh gốc và live JPEG.
Python compileall PASS. Định dạng Python thống nhất bằng Black.
Chưa biên dịch firmware Arduino, chưa chạy Pi/Uno/camera/motor thật, chưa benchmark model ONNX thật, chưa kiểm tra trình duyệt trực quan. Phần xe thật chỉ có hợp đồng hàm, không có thuật toán điều hướng. Mô phỏng không chứng minh độ chính xác dừng hay an toàn điện/cơ khí.

Bản này quét hai ảnh/trạm ở cùng Z. Kiểm thử bổ sung: đổi Z khi đang đi không thay trạng thái, Z mới được lấy khi đến trạm, và đổi trong lúc chụp chỉ tác động lượt sau.
