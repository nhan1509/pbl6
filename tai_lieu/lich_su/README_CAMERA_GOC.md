# Xe nhận diện bệnh lá — quét hai bên, AI chạy trên Pi
Camera USB → Raspberry Pi chạy YOLO26n ONNX → lưu JPEG + kết quả → web.
Có thể chạy cả hai tiến trình trên Pi: `raspberry_pi.main` chụp/nhận diện;
`may_chu.chay_server` chỉ lưu kết quả và phục vụ web, không nạp YOLO.
Giữ `server=http://127.0.0.1:8080` trong camera.json khi chạy chung Pi.
Để điện thoại truy cập, cho hai thiết bị cùng mạng và đặt `XE_BIND=0.0.0.0`
cho tiến trình web trong mạng LAN tin cậy; mở `http://IP_CUA_PI:8080`.
Hai tiến trình dùng cùng XE_TOKEN; không đưa token lên Git.

## Quét tại trạm
Nhập Z (mm) ở mục **Độ cao quét ở trạm** rồi bấm **Lưu Z cho lượt quét kế tiếp**.
Đợi Pi xác nhận đã lưu. Lệnh chỉ lưu thông số trên Pi, không gọi Uno và không làm xe dừng giữa đường.
Nếu đang quét, cả hai ảnh của lượt hiện tại vẫn dùng cùng Z đã chốt. Z mới áp dụng từ lượt sau.
Pi giữ Z đã chọn qua lần khởi động lại; nếu chưa cài, dùng z_mac_dinh trong camera.json.
Đến trạm, xe phải dừng và khóa bánh: nâng đến Z đã chọn → chụp phải → quay trái → chụp trái.
Mỗi trạm có hai ảnh, không chia tầng. Pan 150°/30° là mốc thử chênh 120°.
Sau lượt quét, cụm camera về tư thế nghỉ trước khi xe đi tiếp.
Web có nút Quét phải → trái và Chụp 1 góc; chạy theo lịch dùng cùng cơ chế khi đến trạm.
Pi nhận diện từng ảnh tại chỗ; xe không đợi xác nhận upload.
**Đặt tư thế** là nút chỉnh tay riêng, có thể yêu cầu dừng xe; dùng **Lưu Z** nếu muốn xe chạy tiếp.
Web chỉ vẽ 9 lớp bệnh; lớp healthy vẫn có trong kết quả lưu trữ.

## Chạy với camera USB rời
Xem [CHAY_THU_WEBCAM_USB.md](CHAY_THU_WEBCAM_USB.md) để chạy ảnh và YOLO thật
trên Pi trong khi xe và cơ cấu chưa lắp; laptop chỉ mở web.

## Chạy mô phỏng hoàn toàn trên laptop
Từ thư mục gốc, Python3.10+, tạo venv/activate, `pip install Pillow`.
PowerShell: `$env:XE_TOKEN="thay-token-ngau-nhien-it-nhat-24-ky-tu"`
Terminal1: `python -m may_chu.chay_server`
Terminal2 cùng token: `python -m raspberry_pi.main`
Web http://127.0.0.1:8080. Bấm Bắt đầu chuyến: xe MÔ PHỎNG tới từng trạm, tự chụp/AI mô phỏng, tự gửi; không cần bấm chụp. Tạm dừng/tiếp tục/hủy và về/đổi tư thế/preview đều qua điều phối.
Model không có trong gói. Không xem kết quả mô phỏng là nhận diện thật.
Test: `python -m unittest discover -s kiem_tra` (server port8080 phải trống, chạy trong bản demo không có dữ liệu quan trọng).

## Nguồn yêu cầu
Web và lịch chỉ đưa Lenh vào hàng đợi. dieu_phoi/ là nơi duy nhất quyết định bước tiếp. Phần camera/xe nhận việc, trả SuKien có mã tương ứng. Gửi ảnh và mạng nằm ở worker riêng; không chạy YOLO/HTTP trong vòng điều phối.
Lịch tại cau_hinh/lich_chay.json mặc định tắt. Khi bật: mỗi slot/ngày phát một lần, không bù giờ đã lỡ; restart không tự resume chuyến đang dang dở. Nếu bận, lệnh lịch có thể bị từ chối, không tự chạy muộn.

## Chạy phần cứng
Xem HUONG_DAN_PHAN_CUNG.md. Chốt chân, nguồn, cơ khí và giới hạn trước khi bật DA_XAC_NHAN/phan_cung_da_xac_nhan. Đặt YOLO26n ONNX đã train 10 lớp tại `mo_hinh/yolo26.onnx` trên Pi; cài requirements và cấu hình camera USB.
Bạn kia phải triển khai GiaoDienXe và thay XeChuaGhep tại main.py. Mặc định phần xe thật báo chưa ghép và từ chối chuyển động, KHÔNG giả xác nhận dừng. Muốn thử camera riêng trên bàn, viết adapter bench có quy trình xác nhận riêng, không bật mô phỏng để thử thiết bị thật.
Firmware Uno hiện điều khiển Z (28BYJ-48 5V + ULN2003) và Pan/Tilt SG90. Bánh xe thuộc ESP32, không thêm module bánh vào Uno. Mỗi board có firmware và kết nối USB Serial riêng trên Pi. Đọc HUONG_DAN_SUA_UNO_ULN2003.md cho phiên bản Uno hiện hành.

## Chính sách
Chụp một góc đã đặt. Chỉ chỉnh Z/servo khi xe khóa. Đổi góc xong giữ tạm dừng; Tiếp tục mới đi. Tạm dừng giữ tiến độ, Hủy và về bỏ tuyến còn lại. Khi tạm dừng giữa chụp có thể chụp lại trạm đó khi tiếp tục; ảnh có ID riêng, không đếm lá duy nhất.
Hủy YOLO không ngắt native inference tức thì: chặn bước sau, bỏ phản hồi cũ và chờ worker nhả tài nguyên. Hủy/về không được chạy xe khi camera cũ còn bận. Nếu quá hạn vào LOI, không tự resume.
Tư thế trước khi cho phép xe di chuyển phải được xác nhận phù hợp cơ khí. Quét thành công tự về tư thế nghỉ. Với chụp tay hoặc quét bị hủy/lỗi, module xe phải từ chối di chuyển nếu tư thế không phù hợp phạm vi vận hành đã chốt.

## Lưu trữ
Ảnh gốc + JSON lưu tạm Pi, gửi qua outbox rồi xóa sau ACK server. Web dùng SQLite + ảnh JPEG. Khi mất đường tới web, Pi vẫn quét và nhận diện tại chỗ nếu đã có nhiệm vụ; kết quả chờ gửi lại. Nếu web chạy ngay trên Pi qua loopback thì Wi-Fi mất chỉ ảnh hưởng điện thoại truy cập. Preview RAM1frame, không lưu video/YOLO live. Kiểm tra dung lượng ảnh chờ trước từng lần chụp, chưa chính sách dọn lịch sử server. API trạng thái hiện trả30 bản ghi gần nhất, chưa trang lịch sử phân trang.
Lệnh đã nhận không tự replay sau crash. Chuyến chưa có cơ chế phục hồi tự động sau restart. Web HTML/JS + HTTP polling, không phải React/WebSocket. Token chung là bản demo LAN, cần phân quyền/TLS trước Internet.
