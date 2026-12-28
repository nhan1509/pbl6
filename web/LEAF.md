# Nhận diện lá cà chua trên Raspberry Pi

## Quản lý ảnh đã chụp

Chọn ảnh trong lịch sử hoặc dùng ảnh vừa chụp. **Xem tất cả** hiển thị cả các ảnh ngoài 30 lần gần nhất. Nhấn **Sửa nhãn**, chọn nhãn đầu vào rồi **Lưu nhãn**. Web giữ nguyên dự đoán AI, thời điểm chụp và lựa chọn cho lần chụp tiếp theo. Trên laptop, JPG và JSON chuyển sang thư mục nhãn mới. Trên Pi, nhãn cập nhật trong result.json.

Nút **Xóa ảnh mới nhất** hoặc **Xóa ảnh đang xem** chỉ áp dụng cho ảnh đang hiển thị sau khi xác nhận. Mỗi giao diện quản lý bản lưu riêng. Cổng 8090 chuyển JPG và JSON vào `pbl/KetQuaLaCaChua_ThungRac/<mã ảnh>`. Cổng 8088 chuyển cả thư mục ảnh trên Pi vào `data/leaf-results-trash/`. Các thay đổi không đồng bộ giữa hai thiết bị hoặc cập nhật báo cáo Excel đã xuất.

## Chọn model AI

Trên cả cổng 8088 và 8090, chọn **A00_int8_640ct** (640×640, mặc định) hoặc **B02_int8_256** (256×256) trước khi nhấn **Nhận diện**. Trình duyệt nhớ lựa chọn. Mỗi lần chụp chỉ chạy một model. Tên tệp ONNX thực sự dùng được ghi vào trường `model` của JSON và hiển thị trong lịch sử. Ngưỡng của cả hai là 0,25.

Để cập nhật từ Windows, chạy `Deploy-Leaf.cmd` với gói ngoại tuyến mới, sau đó mở lại `Start-Leaf-Laptop.cmd`. Web trên Pi dùng hai tệp trong `edge/models` hoặc thư mục gốc dự án. Model của nhiệm vụ xe vẫn giữ nguyên.

## Lưu theo nhãn đầu vào trên laptop Windows

Khi Pi đã chạy bản web hỗ trợ Jieli và BRIO, mở `Start-Leaf-Laptop.cmd` trong thư mục `pbl` trên laptop, giữ cửa sổ chạy và vào http://127.0.0.1:8090. Trình phục vụ này dùng Python 3 và chỉ nhận kết nối trên laptop. Pi mặc định là 192.168.2.2 ở cổng 8088. Nếu Pi đổi IP, chạy ví dụ `Start-Leaf-Laptop.cmd 10.42.0.1` từ thư mục pbl sau khi dừng phiên cũ.

Chọn một trong 10 nhãn (9 nhóm bệnh hoặc tác nhân gây hại và lá khỏe), chọn camera rồi nhấn **Nhận diện**. Lựa chọn được giữ cho các ảnh tiếp theo trong cùng trang. Đổi nhãn khi chuyển mẫu. Ảnh JPG đã đánh dấu và tệp JSON cùng tên được ghi vào `pbl/KetQuaLaCaChua/<nhãn>/`. Tên thư mục khớp với bộ mẫu PBL6_TestLa. Trường `input_label` lưu nhãn bạn chọn, còn `detections` lưu dự đoán AI. Trường hợp AI không xác định hoặc dự đoán khác vẫn lưu theo nhãn đầu vào.

Lịch sử trên cổng 8090 hiển thị 30 lần lưu gần nhất trên laptop. Ảnh gốc vẫn nằm trên Pi. Cổng 8088 là giao diện riêng của Pi, chỉ lưu trên Pi. Khi Pi mất kết nối, trang laptop vẫn xem lại được các ảnh kết quả đã lưu.

## Chạy máy chủ trên Pi

Giải nén gói trong một thư mục riêng trên Raspberry Pi OS 64-bit. Mở terminal tại thư mục có scripts, edge và web. Nếu đã có môi trường Python chạy được AI của PBL6 thì chỉ cần kích hoạt môi trường đó và chạy lệnh cuối.

```bash
sudo apt install -y python3-venv python3-opencv
python3 -m venv --system-site-packages .venv-leaf
source .venv-leaf/bin/activate
python -m pip install -r edge/requirements-leaf-inference.txt
python scripts/leaf_web.py --host 0.0.0.0
```

Mở http://127.0.0.1:8088 trên Pi hoặc dùng địa chỉ IP của Pi (xem bằng `hostname -I`) thay cho 127.0.0.1 trên điện thoại cùng mạng. Chỉ dùng trên mạng nội bộ tin cậy vì người truy cập có thể xem ảnh và chụp mà không cần đăng nhập. Bỏ tùy chọn `--host 0.0.0.0` nếu chỉ xem trên Pi. Dừng bằng Ctrl+C.

Cắm một webcam Jieli 4c4a:4a55 vào Pi. Dừng chương trình khác đang dùng camera trước khi mở trang. Máy chủ chọn thiết bị qua sysfs theo VID/PID, dùng V4L2 640×480 và giải phóng camera sau khoảng 5 giây không có yêu cầu. Nếu mất hình, kiểm tra `lsusb`, quyền đọc ghi /dev/video* và hỗ trợ 640×480. Trang tự thử kết nối lại.

Nhấn **Nhận diện** để lấy khung hình mới. YOLO26n chạy trên CPU với ngưỡng 0,25. Các số trong ảnh tương ứng với danh sách dự đoán theo độ tin cậy giảm dần. Khi không có dự đoán đạt ngưỡng, kết quả là chưa xác định. Chọn một mục lịch sử để xem lại và tải tệp.

Mỗi lần lưu tạo thư mục riêng trong `data/leaf-results/` chứa original.jpg, result.jpg và result.json (thời gian, nguồn, model, ngưỡng, thời gian suy luận, nhãn gốc, điểm và tọa độ xyxy theo pixel). Giao diện hiện 30 lần gần nhất. Tệp cũ vẫn còn trên đĩa, cần theo dõi dung lượng thẻ nhớ.

## Thử không cần webcam

Trong gói ZIP có ảnh mẫu từ PBL6_TestLa. Chạy `python scripts/leaf_web.py --sample sample.jpg` rồi mở http://127.0.0.1:8088. Ảnh thử được lưu riêng trong `data/leaf-demo/`. Khi chạy từ mã nguồn, thay sample.jpg bằng đường dẫn ảnh thật.

Không chạy giao diện này đồng thời với nhiệm vụ xe có dùng chung webcam. Chương trình không khởi tạo phần cứng điều khiển xe.
