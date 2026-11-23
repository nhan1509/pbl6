> Bản chính hiện tại không dùng A2/A3/A4 và không tự HOME. Xem [BAN_CHINH_KHONG_CONG_TAC.md](../BAN_CHINH_KHONG_CONG_TAC.md); mô tả limit/homing bên dưới thuộc bản cũ hoặc bản thử phụ.

> Bản hướng dẫn cũ được giữ để đối chiếu. Với xe ESP32 + camera trạm, ưu tiên README.md, BAT_DAU_TRIEN_KHAI.md và GIAO_THUC_PI_ESP32.md.

# Luồng và hợp đồng
## Tự động
Lịch hoặc web -> Lenh BAT_DAU_CHUYEN -> điều phối -> xe.di_den -> DEN_TRAM (đã dừng/khóa) -> camera.bat_dau -> CAMERA_XONG -> lưu outbox -> trạm tiếp. Không chờ upload xong mới đi; outbox xử lý độc lập. Khi vùng lưu đầy, công việc camera báo lỗi và giữ xe dừng.
## Điều khiển tay
Web -> DAT (loai tu_the) -> điều phối yêu cầu dung -> DA_DUNG -> chờ camera cũ nhả -> đặt góc -> TAM_DUNG. TIEP_TUC mới tiếp tục tuyến.
## Dừng/hủy
Ưu tiên trong hàng đợi main. Tạo generation mới, bỏ sự kiện generation cũ. Camera hủy theo kiểu hợp tác; inference native không bị ngắt cứng. Hết thời gian chờ vào LOI, không tự di chuyển.
## Điểm vào công khai
Lenh(ma,loai,tham_so), SuKien(ma,loai,du_lieu). main thread là nơi duy nhất gọi BoDieuPhoi.nhan/su_kien/tick. Worker chỉ đặt sự kiện vào queue. Không truy cập/sửa state trực tiếp từ worker.
DichVuCamera.bat_dau(ma,data), ban(), huy(), close(). TacVu.thuc_hien chỉ chạy từ worker camera.
GiaoDienXe ở phan_xe/giao_dien.py: dung, di_den, ve, da_khoa, cap_nhat, close. Tất cả thao tác động cơ phải giữ quy tắc khóa, giới hạn tốc độ và stop trên lỗi.
## Tham số lệnh web
BAT_DAU_CHUYEN: tram là danh sách mã trạm. DI_DEN_TRAM: tram là chuỗi, sau đến trạm sẽ chụp một ảnh. TIEP_TUC: tiếp tục trạm hiện tại. TAM_DUNG/DUNG: giữ tuyến. HUY_VA_VE: xóa tuyến, chạy về. home/tu_the/chup: như giao diện camera.
ACK công việc bắt đầu tuyến nghĩa là đã tiếp nhận, không phải đã hoàn thành cả tuyến. Tiến độ lấy từ trạng thái robot và ảnh gắn ma_chuyen.
## Giới hạn
Lệnh web chịu độ trễ HTTP/mạng; không phải E-stop. Các worker mạng có timeout3s. Khi mất mạng không điều khiển web được, Pi tiếp tục quy tắc tại chỗ; E-stop vật lý vẫn độc lập. Chưa hỗ trợ nhiều robot/nhiều user phân quyền trong bản demo này.
