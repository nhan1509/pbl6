# FSM được bảo toàn

Cập nhật BFD-1000: FIND_LINE chấp nhận bất kỳ trong 5 mắt đã debounce, giữ
số chu kỳ xác nhận cũ. ALIGN_LINE chỉ chấp nhận L5=00100 ba chu kỳ;
hai mắt trong được dùng để chỉnh trái/phải. Các tham chiếu LCR=010 bên dưới
là mô tả lịch sử của bản 3 mắt. Các phase quay/sonar và guard giữ nguyên.

RobotStateMachine thực hiện chuyển mode, RobotApp/ObstacleAvoidance quyết định
chuyển theo dữ liệu, SafetyManager thực hiện abort tập trung. Số enum giữ nguyên.

```mermaid
stateDiagram-v2
  [*] --> MANUAL
  MANUAL --> FOLLOW_LINE: A
  FOLLOW_LINE --> CHECK_SIDES: vật cản được xác nhận
  CHECK_SIDES --> TURN_OUT: chọn bên đủ khoảng trống
  TURN_OUT --> OFFSET_OUT: đủ góc và front clear
  OFFSET_OUT --> TURN_PARALLEL: sonar xác nhận mép và đủ biên thân
  TURN_PARALLEL --> BYPASS: đủ góc
  BYPASS --> FORWARD_CLEAR: xác nhận hết vật bên cạnh
  FORWARD_CLEAR --> TURN_IN: đủ quãng đường thân
  TURN_IN --> FIND_LINE: đủ góc
  FIND_LINE --> ALIGN_HEADING: xác nhận line
  ALIGN_HEADING --> ALIGN_LINE: khôi phục hướng
  ALIGN_LINE --> FOLLOW_LINE: line giữa ổn định
  ABORTED --> MANUAL: S hoặc M
```

Từ mọi mode, S/M về MANUAL và dừng; F/B/L/R về MANUAL rồi điều khiển trực tiếp
như bản gốc. A khi ABORTED bị từ chối; refactor không thêm khóa manual mới.

| Số / Mode | Hành động và điều kiện thành công | Giới hạn lỗi riêng |
| --- | --- | --- |
| 0 MANUAL | Không chạy AUTO; motor theo lệnh manual hoặc dừng | Không áp dụng safety AUTO |
| 1 FOLLOW_LINE | PD/EMA và recovery line; hai mẫu front gần được xác nhận, sonar OK → CHECK_SIDES | Dừng theo policy mất line/sonar; guard và watchdog vẫn áp dụng |
| 2 CHECK_SIDES | Dừng; hai bên có mẫu mới clear ≥5 cm gồm offset; ít nhất một bên clear ≥20 cm. Ưu tiên phải nếu đủ chỗ và không kém trái quá 2 cm | 1.500 ms |
| 3 TURN_OUT | Quay ra ngoài 90° bằng encoder; hai mẫu front mới clear ≥15 cm tại góc đích → OFFSET_OUT | 6.000 ms |
| 9 OFFSET_OUT | Sonar thấy mặt vật hai lần, sau đó ba mẫu clear; ≥350 ms từ lần thấy cuối và đi thêm đủ biên thân từ mép → TURN_PARALLEL | 8.000 ms hoặc >80 cm |
| 10 TURN_PARALLEL | Quay song song hướng cũ theo encoder → BYPASS | 6.000 ms |
| 4 BYPASS | Đi thẳng đồng bộ encoder, không lái vào tường; thấy vật hai lần rồi ba mẫu clear, ≥8 cm và ≥350 ms từ lần thấy cuối → FORWARD_CLEAR | 12.000 ms hoặc >120 cm |
| 6 FORWARD_CLEAR | Đi thêm edgeBodyMarginCm theo encoder → TURN_IN | 8.000 ms |
| 5 TURN_IN | Quay vào line theo encoder → FIND_LINE | 6.000 ms |
| 7 FIND_LINE | Đi vào line; thấy bất kỳ mắt debounce ba chu kỳ liên tiếp → ALIGN_HEADING | 8.000 ms hoặc >max(45, measuredOffset + 16 + 4) cm |
| 11 ALIGN_HEADING | Quay khôi phục hướng chạy theo encoder → ALIGN_LINE | 6.000 ms |
| 8 ALIGN_LINE | Chỉnh cục bộ; LCR=010 ba chu kỳ liên tiếp → FOLLOW_LINE | 8.000 ms |
| 12 ABORTED | Dừng, ghi lý do/FAILED_STATE; A không khởi động trực tiếp | Không tự phục hồi |

Xác nhận sonar chỉ đếm khi sequence đổi; xác nhận line đếm chu kỳ điều khiển.
Giới hạn thời gian/quãng đường là lỗi, không thay cho điều kiện thành công.

## Hình học và guard

Đích mỗi bánh khi quay: π × track × 90 / 360 × hệ số chiều quay. Mỗi bánh đủ
đích dừng riêng; pha thẳng dùng quãng đường bánh chậm hơn.
`edgeBodyMarginCm()` = sonar-to-rear 25 + nửa rộng 8 + gap 4 = 37 cm.
Mép vẫn phải được sonar xác nhận trước khi dùng biên thân này.
OFFSET faceLimit = obstacleReference + 25 + 8 cm; clear cần thêm gap và offset.
BYPASS thấy vật trong ngưỡng biên thân + offset; clear cần thêm gap.

confirmedClear cần sonar OK, hai raw thật liên tiếp và filtered đạt ngưỡng.
NO_ECHO/HELD không xác nhận clearance hoặc mép.
AUTO abort khi bên ≤4 cm cộng offset, hoặc front ≤5 cm; tổng né >45.000 ms.
Ngoài TURN_OUT, front gần ≤10 cm abort trước xử lý pha. TURN_OUT cho phép vật
đã biết còn trong tia front nhưng front vẫn phải usable và guard khẩn cấp còn hiệu lực.

Quay/ALIGN_LINE cần cả hai bên clear với margin 1 cm; tịnh tiến cần front
clear và sonar phía vật usable. Unknown dừng tại mode hiện tại; >1.500 ms
thì abort. Khi phục hồi, thời gian dừng được cộng vào stateSince và
wallLastSeenAt nếu đã thấy tường, không trừ khỏi tổng thời gian né.

Pha chuyển động mới chờ encoder yên ≥200 ms; quá 1.500 ms còn xung thì abort.
Sau đó reset phase để loại xung trôi. Pha quay kiểm tra lệch bánh/overshoot.
EncoderMonitor chạy sau lệnh mới, dùng target/actual PWM và motion context.
Đây là mô tả code hiện có, không phải kết quả chạy xe thật.
