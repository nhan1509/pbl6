> Bản chính hiện tại không dùng A2/A3/A4 và không tự HOME. Xem [BAN_CHINH_KHONG_CONG_TAC.md](BAN_CHINH_KHONG_CONG_TAC.md); mô tả limit/homing bên dưới thuộc bản cũ hoặc bản thử phụ.

> **Cập nhật: không dùng nút E-stop, A4 để trống. Giữ hai limit A2/A3, STOP phần mềm và watchdog. Ngắt đúng nguồn motor khi cần dừng bằng phần cứng.**

# Cách dễ nhất: đo một đoạn ngắn, chương trình tính bước/mm

Mục tiêu Z của m khoảng **35 cm = 350 mm**, hiện là dự kiến, chưa phải giới hạn đã đo.
Không cần tính tỷ số hộp số hoặc thông số vít me để bắt đầu. Cần cơ cấu nâng đã lắp;
motor quay rời không cho biết camera sẽ đi được bao nhiêu mm.

## Chuẩn bị một lần

- Tháo camera/servo và tải khỏi cụm nâng; motor vẫn nối cơ cấu để đo dịch chuyển không tải.
- Đặt cụm ở vùng giữa hành trình, còn chỗ chạy ngắn cả hai phía; kiểm tra cơ cấu giữ tải khi mất điện trước khi lắp lại camera.
- Đấu hai limit NC vào A2/A3, kiểm tra đúng LOW bình thường/HIGH kích hoạt. A4 để trống.
  Không nối tắt limit để bỏ qua bảo vệ; ngắt đúng nguồn motor khi cần dừng bằng phần cứng.
- Cấp nguồn 5V ngoài cho ULN2003, GND chung Uno. Không cấp nguồn servo khi đo Z.
- Mở folder `kiem_tra_phan_cung/hieu_chuan_z` trong VS Code → Build → Upload → Monitor 115200.
  Đây là firmware riêng, không cần đổi DA_XAC_NHAN của bản chính.

## Làm theo thứ tự

1. Gõ `TRANG_THAI`. DUOI/TREN phải =0 khi bình thường; A4 hiển thị KHONG_DUNG. Thử từng công tắc
   thấy giá trị đổi =1, rồi đưa về trạng thái bình thường. Sai tín hiệu thì kiểm tra dây trước.
2. Gõ `SAN_SANG`, rồi `LEN 10`. Chỉ đi 10 half-step để xác nhận chiều, có thể rất khó thấy.
   Nếu đi xuống, dừng/tắt nguồn, sửa `DAO_CHIEU_Z` trong cấu hình chân rồi Build/Upload lại.
3. Chạy cùng chiều vài đoạn nhỏ để lấy hết độ rơ; luôn đợi `XONG_DOAN_NGAN`.
4. Gõ `DAT_MOC` rồi đánh dấu vị trí hiện tại trên thước. Lệnh chỉ đặt mốc đếm, không di chuyển.
5. Gõ `LEN 100`. Nếu đi quá ít, lặp lại hoặc tăng dần đến `LEN 1000` mỗi lần.
   Mỗi lệnh tối đa 1000 half-step; đợi xong rồi mới gửi lệnh kế tiếp. Không cố chạy hết 35 cm.
   `DUNG` ngừng bước nếu cần. Bước giới hạn không bảo đảm một khoảng mm cố định khi chưa đo cơ cấu.
6. Đo **độ dịch chuyển từ mốc**, nên khoảng 10–20 mm nếu cơ cấu và vùng trống cho phép.
   Ví dụ đo đúng 10 mm thì gõ `DO 10`; đo 12.5 mm thì gõ `DO 12.5`.
7. Chương trình in `BUOC_MM=...`: gửi lại dòng này và số mm đã đo cho mình.

Không đổi chiều sau DAT_MOC. Nếu đã đổi chiều hoặc kẹt/mất bước, đặt lại mốc và đo lại.
Nên kiểm chứng kết quả bằng một đoạn cùng chiều khác; bộ đếm ghi bước lệnh, không phát hiện mọi mất bước.
Chương trình không tự lưu/ghi đè thông số vào bản chính và không tự mở khóa chạy xe.

## Sau đo

Điền kết quả vào BUOC_MM của bản chính. Đo hành trình hữu dụng từ Home đã nhả limit
để đặt Z_MAX và đồng bộ camera.json.z_max_mm. Không điền 350 chỉ vì thanh trượt dài khoảng 35 cm.
Đo khoảng lùi nhả limit, góc servo và thời gian nâng; giữ đầy đủ bảo vệ trước khi mở khóa.
Ở 200 half-step/giây, thời gian đi L mm xấp xỉ `L × BUOC_MM / 200` giây:
với 28BYJ-48 giảm tốc, hành trình dài có thể chậm, phải đồng bộ timeout Uno/Pi/điều phối theo thời gian thật.
Chỉ nạp bản chính sau khi kiểm chứng cấu hình; bản hiệu chuẩn này không nhận giao thức Pi HOME/POSE.

Một trong hai limit HIGH sẽ dừng và khóa bài thử; không tự chạy lại khi nhả công tắc.
Kiểm tra nguyên nhân và giải phóng cơ khí an toàn trước khi gõ SAN_SANG lại.
Firmware giữ pha cuối khi dừng, không tự cắt điện. Cơ khí có thể tự giữ tải dù motor mất điện; kiểm chứng với tải thật.
