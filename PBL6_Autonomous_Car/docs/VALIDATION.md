# Kiểm chứng bản line-only — 2026-11-27

## Cua gấp bằng hai bánh ngược chiều

Sau phản hồi A không chạy với cả 1100 và 0011 dù F/L chạy, thay cua một bánh
bằng bánh trong lùi PWM135, bánh ngoài tiến PWM210–220. Đây là phương án cần
test trên xe, chưa kết luận nguyên nhân phần cứng. Giữ BASE135, boost70ms,
log tự động500ms và recovery có giới hạn như trước.
Host suite PASS: 1100/1000/0011/0001 đều có đúng chiều GPIO/PWM sau ramp;
đổi từ tiến sang lùi và ngược lại qua PWM0, về 0110 chạy thẳng, S dừng ngay.
Toàn bộ pattern, Serial, timer, PWM và hai entry point vẫn PASS.
PlatformIO esp32devkit_v1 SUCCESS, 23,82 giây; RAM21.096 byte,
Flash304.771 byte. Chưa nạp bo hoặc thử trên xe.

## Tăng lực khởi động và cua

BASE135, boost khởi động PWM190/70ms, cua gấp 210–220; boost bánh trong
giới hạn theo tỷ lệ PWM danh định. Ramp dùng trạng thái riêng, không tích lũy
xung boost. Recovery không boost và hạ ngay về giới hạn PWM120 hoặc PWM90.
Host suite PASS: hết xung tại 70ms, không tái kích khi bánh đang chạy, không
đảo hướng cua khi bánh trong khởi động lại, S ngắt boost, mất line hủy boost,
timer qua millis wrap; toàn bộ 16 pattern và hai entry point vẫn PASS.
PlatformIO esp32devkit_v1 SUCCESS, 18,55 giây; RAM 21.096 byte,
Flash 304.767 byte. Chưa nạp bo hoặc kiểm chứng lực kéo/tốc độ trên xe.
Các mục dưới đây ghi lại các phiên bản trước.

## Sửa timer Serial làm F/B/L/R dừng ngay

Đã tái hiện lỗi trước khi sửa: mock cho thời gian tăng 1ms mỗi byte Serial
và 3ms khi in log. Lệnh F/B/L/R đặt testStarted sau timestamp đầu tick;
now-testStarted bị unsigned underflow nên MOTOR_TEST_COMPLETE xảy ra ngay.
Test mới thất bại trên source cũ, PASS sau khi cập nhật now=millis() sau
pollSerial. Mỗi hướng vẫn giữ đủ 700ms tính từ lúc bắt đầu; S ngắt sớm.
Kiểm tra cả lịch điều khiển khi A làm thời gian tăng trong lúc xử lý lệnh.
Không thay đổi PWM, GPIO, cực tính hoặc thuật toán line trong lần sửa timer.
Test host PASS toàn bộ suite và cả hai entry point; build ESP32 SUCCESS,
exit code 0, 18,69 giây, RAM 21.080 byte, Flash 304.343 byte. Chưa nạp bo.

## Source chính thống nhất và hình học thực tế

Hiện tại chỉ dùng 4 mắt GPIO16/36/39/17 tại -3/-1/+1/+3 cm. Kiểm tra độc lập
vị trí từng mắt, cặp 1100=-2cm, 0011=+2cm, 0110=0cm. HARD_TURN từ |POS_CM|>=2;
bánh ngoài tối thiểu 180, tối đa 220; inner-only base110 ổn định 90/156.
Khôi phục khi mất line ở cua dùng PWM120, thời hạn 250ms không đổi.

Sketch .ino cũ chứa sonar/encoder/Pi đã chuyển sang archive; entry tên cũ
include chung LineFollower.cpp/main.cpp nên không còn source tự hành cũ
hoạt động song song. Test host PASS tất cả 16 pattern, geometry, góc cua,
PD/debounce/Serial/dừng, setup/loop production và wrapper .ino. Chưa build
wrapper bằng Arduino IDE/CLI; build ESP32 chính bằng PlatformIO SUCCESS,
exit code 0, 19,57 giây, RAM 21.080 byte (6,4%), Flash 304.335 byte (23,2%).
Chưa nạp hoặc chạy xe thật. Các mục bên dưới là lịch sử các phiên trước.

## Cập nhật cua gấp và phục hồi có hướng

Mắt ngoài/cặp cùng bên có |position|>=1,5 dùng pivot bánh trong 0, bánh ngoài
ít nhất 160, giới hạn 210. Mất line sau lệch trái/phải pivot về hướng vừa thấy
tối đa 250ms ở PWM110; sau giữa 0110 giữ khoảng mù thẳng 120ms. Hết hạn dừng.
Về 0110 xóa lỗi lái cũ; đổi phía bỏ EMA sai dấu. Test host PASS cho 16 pattern,
cua đối xứng, chuỗi giữa → cua gấp → mất line → bắt lại phía đối diện → giữa,
thời hạn phục hồi, stop và đảo mức HIGH/LOW. Không kết luận xe thật đã ôm cua.
F/B/L/R đổi thành test 700ms ở BASE, ACTION riêng cho từng hướng; test kiểm tra
đúng dấu PWM, thời điểm tự dừng, S ngắt sớm và millis wrap.
Build ESP32 SUCCESS, exit code 0, 18,33 giây; RAM 21.080 byte (6,4%),
Flash 304.331 byte (23,2%). Chưa nạp hoặc kiểm tra cơ khí trên xe.

## Cập nhật cua và mức đen HIGH

BLACK_HIGH mặc định true. Bánh ngoài được cộng thêm 20 PWM tại mắt trong,
40 PWM tại mắt ngoài, giới hạn 210. Base vẫn 90–180, PWM tối thiểu 90, ramp
tăng 12 mỗi chu kỳ 10ms. Mẫu đi giữa không cộng tốc. Test host PASS:
đủ 16 pattern, P0/P1, PWM/ramp/dừng, cua trái/phải đối xứng, boost tăng theo
độ lệch, saturation 210, trở về tốc độ cơ sở khi giữa và stop sau mất line.
Không khẳng định đã cải thiện bám cua trên xe thật khi chưa chạy thử.
Build ESP32 SUCCESS, exit code 0, 25,01 giây; RAM 21.080 byte (6,4%),
Flash 304.003 byte (23,2%). Chưa nạp firmware cập nhật lên bo.

## Bản hiện tại: bỏ mắt giữa hỏng, còn 4 mắt

Chỉ khởi tạo/đọc GPIO16, 36, 39, 17. GPIO32 không được đọc hoặc cấu hình;
test bật/tắt tín hiệu GPIO32 xác nhận không tác động đến kết quả/PWM.
Weights -2, -1, +1, +2; 0110 có vị trí 0. Log RAW/LINE có 4 bit.
Đã chạy PASS toàn bộ 16 pattern, hướng PD, debounce 4 mắt, P0/P1, motor test,
parser, stop, PWM và setup/loop thật trên mock. Test riêng xác nhận 0000
không cho start, khoảng mù chỉ được đi chậm tối đa 120ms sau thấy line ở
mắt trong, bắt lại được mắt trong đối diện và dừng khi hết hạn.

Build ESP32 **SUCCESS**, 11,95 giây, RAM 21.080 byte (6,4%), Flash 303.943
byte (23,2%). Chưa nạp/thử trên xe. Các kết quả 5 mắt bên dưới là lịch sử.

Firmware mới thay toàn bộ src/include cũ, không build các module sonar,
encoder, Pi hoặc né vật cản. Bản cũ được chuyển ra archive để bảo toàn các
thay đổi local; không còn được include từ firmware hiện tại.

Đã chạy g++ C++11 với -Wall -Wextra -pedantic -Werror, module controller
biên dịch riêng rồi liên kết. Tất cả PASS:

- 32 mẫu GPIO, vị trí trọng số, phân loại line hợp lệ và hướng rẽ.
- Debounce độc lập mỗi mắt và bỏ nhiễu ngắn hơn 5ms.
- Mất line/all-black/nhóm rời dừng và không tự chạy lại.
- P0/P1 dừng trước khi đổi mức nhận đen, log raw/line nhất quán.
- Sàn PWM90, giới hạn PWM180, tốc độ không hợp lệ và stop bằng 0.
- Motor test F/B/L/R đúng hướng, tự dừng ở 300ms, S ngắt sớm.
- Serial LF/CRLF/chữ thường/idle timeout/overflow, D/Q, millis wrap.
- LEDC attach lỗi không cho bật chạy.
- setup/loop production với lệnh Serial A/S trên mock, không thiết lập
  chân sonar/encoder hoặc khóa Pi.

Build ESP32 bằng PlatformIO env esp32devkit_v1: **SUCCESS**, exit code 0,
34,31 giây; Arduino ESP32 3.3.3. RAM 21.064 byte (6,4%), Flash 303.811 byte
(23,2%). Firmware tạo tại `.pio/build/esp32devkit_v1/firmware.bin`.

Chưa nạp firmware mới, chưa chạy thử xe thật. Reset khi nhấc cảm biến hoặc
RAW cố định không được coi là đã khắc phục bằng việc viết lại code.
