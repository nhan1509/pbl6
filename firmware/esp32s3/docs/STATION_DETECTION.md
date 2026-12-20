# Thiết kế nhận diện trạm

Mốc quan sát nằm ở hàng mắt, **100 mm phía trước trục bánh**. Độ lệch từ hàng mắt tới vị trí camera và quãng phanh cần đo riêng trước khi lập lịch dừng.

| Thông số danh nghĩa | Giá trị |
|---|---|
| Line chính | 30 mm |
| Vạch ngang | 80 mm theo chiều ngang xe, 30 mm theo chiều chạy |
| Gap trắng giữa mép vạch | 35 mm, cách hiểu mép-mép chưa VERIFIED |
| Pitch nếu gap trắng đúng thiết kế | 65 mm |
| Chiều dài cụm START / STATION / END | 30 / 95 / 160 mm |
| Biên phủ lý tưởng | Hàng mắt 75 mm và vạch 80 mm để lại 2,5 mm mỗi bên khi cân giữa |

## Chiến lược cần triển khai và so sánh

- **STRICT_ALL_BLACK** mở ứng viên khi `1111`. Bắt cạnh theo thời gian đã lọc, đo bề rộng bằng encoder. Xe lệch tâm hoặc xoay có thể làm mất một mắt ngoài do biên phủ nhỏ.
- **TEMPORAL_OUTER_SENSORS** xem trình tự hai mắt ngoài trong cửa sổ thời gian/quãng đường, kết hợp mẫu trong và trạng thái điều hướng. Cần test phân biệt cua, giao tuyến và vạch ngang trên các góc tới khác nhau trước khi bật.
- FSM dự kiến đi từ tìm vạch → đo từng vạch/gap → chờ hết cụm → phân loại hoặc báo lỗi. Giới hạn bề rộng, gap, khoảng xác nhận và timeout lấy từ cấu hình đã đo. Chỉ kết luận sau khoảng xác nhận hết cụm. Ánh xạ một vạch START, hai vạch STATION, ba vạch END. Cụm sai hoặc gián đoạn báo lỗi. Sau mỗi kết luận dùng trạng thái và quãng rời cụm để chống đếm trùng.
- Hợp nhất line pattern, timestamp, encoder, tốc độ ước lượng và trạng thái xe. Tại 10,2102 mm/xung danh nghĩa, 30 mm chỉ xấp xỉ ba xung. Đánh giá sai số lượng tử hóa khi đặt dung sai. Đo giới hạn tìm lại line, dừng và timeout bằng dữ liệu thật.
- Tuyến mới chỉ cần đúng quy cách và vị trí xuất phát. Danh sách trạm phát sinh khi đọc tuyến. Thiết kế không cần số trạm, chiều dài tuyến hoặc khoảng cách giữa các trạm khai báo trước.

Phase 2A chỉ hiển thị MARKER_CANDIDATE, không phát START/STATION/END. Khi kiểm tra sau, lưu vết thời gian, mask và xung qua hơn một kiểu cua, marker đặt lệch và cụm sai.
