# Kiểm tra bốn mắt line

Kê xe và giữ motor DISARM. Đặt hàng cảm biến phía trước trục bánh **100 mm**. Đọc theo thứ tự trái sang phải S1→S4, tương ứng GPIO10→13. Giá trị vị trí là −37,5, −7,5, +7,5, +37,5 mm.

1. Gửi `LINE_READ` để xem mức raw và giá trị riêng từng GPIO. Dùng nền trắng đồng nhất rồi vạch đen phủ từng mắt. Ghi bảng raw của cả bốn mắt trong mỗi trường hợp.
2. Chọn `LINE_POLARITY HIGH` nếu mức điện là HIGH trên đen, hoặc `LINE_POLARITY LOW` nếu ngược lại. Sau chuẩn hóa, bit 1 nghĩa là thấy đen. Thiết lập bench bắt đầu `UNSET`, giữ trong RAM và mất khi reset.
3. Đặt hàng mắt cân giữa line 30 mm và quan sát `0110 / CENTERED`. Di chuyển ngang để thấy offset âm ở trái và dương ở phải. Trong mẫu liên tục, offset là trung bình vị trí vật lý của các mắt thấy đen. Hai mắt trái `1100` cho −22,5 mm.
4. `0000` là LOST, `1111` là MARKER_CANDIDATE. Các mẫu rời `0101`, `1001`, `1010`, `1011`, `1101` là DISCONTINUOUS. Các mẫu còn lại là TRACK, trừ mẫu CENTERED. LOST, mẫu rời và ứng viên marker có offset `NA`.
5. Bật `LINE_MONITOR ON` để theo dõi khi di chuyển xe bằng tay, rồi `LINE_MONITOR OFF`. Ghi chiều cao và ngưỡng tại các điều kiện ánh sáng khác nhau. Ghi lại tình huống hai mắt có mức đen khác nhau trước khi chốt polarity chung.
