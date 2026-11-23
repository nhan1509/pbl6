> Cấu hình Uno mới: không dùng nút E-stop/A4; xem KHONG_DUNG_ESTOP.md. Các nhắc tới E-stop bên dưới là mô tả phiên bản trước.

> Tài liệu ghi lần kiểm chứng trước. Cập nhật Uno ULN2003 ngày 22/11/2026: xem KIEM_CHUNG_ULN2003.md.

# Kiểm chứng bản tích hợp — 21/11/2026

## Đã kiểm tra trên máy phát triển
- 24 bài unittest Python: điều phối, nhận trạm, khóa dừng, lỗi AI, outbox,
  nhận màu/hình dạng bằng ảnh tổng hợp và HTTP end-to-end.
- HTTP end-to-end: server + Pi mô phỏng, START → 6 trạm → END; nhận đủ 12 JPEG
  phải/trái trên server, metadata và preview; không bấm chụp từng trạm.
- Adapter thực với transport/camera giả: 6 trạm và END, không đếm lặp frame,
  không đếm lại vạch cũ, bỏ phản hồi HOLD sai ID, kiểm tra mốc khi dừng,
  END sớm, mất frame, mất telemetry, trạng thái xe sai, không tự tiếp tục sau END.
- C++ host code xe nguyên thuật toán ở chế độ standalone: suite né vật,
  suite encoder và mô phỏng thứ tự prototype Arduino đều PASS.
- C++ host chế độ Pi: khóa startup, giới hạn PWM, encoder quiet, chặn legacy,
  từ chối ID cũ, timeout heartbeat và chốt lỗi đều PASS.
- Python compileall PASS.

## Chưa xác minh
- Không có arduino-cli/ESP32 SDK tại môi trường kiểm tra: CHƯA build firmware
  với ESP32 core thật, CHƯA upload hoặc chạy ESP32/Uno/camera/motor thật.
- Firmware Uno hiện đã đổi sang ULN2003; vẫn cần kiểm chứng homing, bước/mm, timer servo,
  limit NC, dòng nguồn và chống rơi trục Z.
- Chưa chạy YOLO ONNX thật và chưa đo lại 12 ms trên Pi trong pipeline ghép.
- Mốc đỏ/END xanh, HSV, góc, ROI và vùng dừng là cấu hình khởi đầu, chưa hiệu chỉnh.
- Chưa đo sai số dừng, tải/rung/nhiệt, độ trễ camera thật và khả năng qua cua.
- Cảm biến line/encoder không chứng minh vị trí tuyệt đối; mốc không mã vẫn có
  thể bị bỏ sót và đếm sai. Đây chưa phải hệ định vị có bảo đảm không bỏ trạm.
- Chuỗi phần mềm HOLD/watchdog không thay thế E-stop phần cứng hoặc bộ phanh.

## Chạy lại
```bash
python kiem_tra/chay_tat_ca.py
```
Nếu thiếu g++ hoặc OpenCV, báo chưa kiểm tra phần đó; không hiểu skip là PASS.
Đọc BAT_DAU_TRIEN_KHAI.md trước khi bật các cờ xác nhận phần cứng.
