> Xe hiện hành: ../PBL6_Autonomous_Car/. Xem ../THAY_DOI_XE_MOI.md; giao thức giữ nguyên, RUN/CAP chỉ PWM90–100. Mô tả đường dẫn xe cũ bên dưới là lịch sử.

> Bản hướng dẫn cũ được giữ để đối chiếu. Với xe ESP32 + camera trạm, ưu tiên README.md, BAT_DAU_TRIEN_KHAI.md và GIAO_THUC_PI_ESP32.md.

# Giao diện tích hợp
1. Đọc raspberry_pi/phan_xe/giao_dien.py, triển khai cùng chữ ký.
2. Phát SuKien(ma,loai,data). DA_DUNG/DEN_TRAM/DA_VE phải khớp mã nhận, chỉ phát sau đứng yên và khóa lệnh bánh. LOI_XE phát ngay khi không chắc chắn.
3. da_khoa() phải False khi trạng thái cũ, mất camera/Uno hoặc chưa xác nhận. True không chỉ dựa trên ACK STOP.
4. dung() không blocking, thay thế lộ trình cũ. cap_nhat() không chứa vòng chờ hay sleep dài. Code camera không tự gọi xe.
5. main.py khởi tạo một owner Serial và truyền vào module của bạn. Uno.lenh hiện chờ đồng bộ nên module xe không gọi nó từ vòng điều phối; triển khai worker hoặc mở rộng broker giao thức khi thêm PWM, không thêm cổng Serial thứ hai.
6. Firmware hiện bench camera: tích hợp thêm khóa bánh/camera và watchdog motor; các lệnh STOP/HB đang cho camera, chưa được coi là cơ chế dừng bánh. E-stop phần cứng độc lập.
7. Mọi tài nguyên thiết bị chỉ có một owner. Preview/capture lá dùng chung CameraUSB và lock. PiCam CSI thuộc riêng module dò đường; web không mở trực tiếp camera.
