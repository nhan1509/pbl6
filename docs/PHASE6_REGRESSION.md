# PBL6-V2 · Hồi quy Phase 6

| Hạng mục | Kết quả |
| --- | --- |
| `scripts/check.py` | PASS trên Windows: 59 test edge, 5 test contract, 10 test integration. 27 vector Serial V1 dùng chung và các test boot/bench cũ đạt. |
| Bộ lập PWM | PASS trên host: thẳng, vi sai trái/phải, bão hòa hai bánh, bánh đích 0, giới hạn chiều, kiểm tra lookahead/confidence, frame cũ/trùng, mất line và camera fault. |
| Đầu ra mock | PASS trên host: cần ARM mô phỏng, lệnh trùng không gia hạn lease, mất line thu hồi ARM, dữ liệu hồi phục không tự chạy lại và E_STOP khóa đầu ra. |
| CLI dry-run | PASS với camera và USB mock: camera mở trước Serial, có PWM dự kiến, giao dịch ổn định gồm HELLO lúc mở và STOP lúc đóng. |
| CLI giá kê với mock | PASS: cần V1 capability và thao tác ARM riêng. Mất line dừng PWM, có lại line không tự chạy. CLI yêu cầu terminal tương tác cho LIFTED và FIELD. |
| Web debug | PASS kiểm tra cục bộ: HTTP trả JSON, HTML và stream MJPEG. Lượt giả lập ghi PWM áp dụng khác 0 sau ARM mô phỏng và bằng 0 khi LOST. |
| Cập nhật từ gói Phase 5 | Gói cũ thiếu `camera_debug.py`. Đã chạy thành công mock có preview trong bản giải nén gói Phase 5 sau khi bổ sung đủ các tệp theo lệnh SCP. Kiểm thử dry-run `--no-web` cũng đạt khi các import preview bị chặn. |
| Hồi quy ảnh thật | PASS các assertion có sẵn cho sai số tâm 15 px, 17,5 px và 7 px. Suite Phase 2/3 tiếp tục chạy các cảnh đường thẳng lệch trái/phải, cua hai phía, marker ngang và line sát biên. |
| Lỗi đường Serial V1 | PASS trên các suite Phase 5 hiện có: USB mất kết nối, reconnect, reset, Pi restart, heartbeat, lease, dữ liệu stale, lệnh trùng và lỗi encoder. |
| Firmware ESP32-S3 | PASS `firmware/esp32s3/test/run_host.py`: PWM một bánh, cap 170, chống gia hạn lease bằng lệnh trùng, lỗi thiếu xung, mất heartbeat, USB disconnect và E_STOP. Build thành công `n8r2`, `n8r2_serial_bench`, `n8r2_pwm_lifted`, `n8r2_bench`. |
| Camera IMX708 + ESP32 thật với CLI Phase 6B | PASS cho tracking, preview qua tunnel và Serial ở chế độ khóa. Log 60 giây ghi 299 mẫu telemetry, 0 lần rớt Serial và đóng cổng bình thường. Người vận hành xác nhận ảnh nhận diện tốt trên trình duyệt. Kiểm tra trực tiếp qua tunnel nhận trang HTML, JSON và một frame MJPEG đầy đủ. Một mẫu trực tiếp tại frame 5814 ghi `LOST`, PWM dự kiến và PWM áp dụng đều `[0, 0]`, Serial vẫn `LOCKED`. Kiểm tra có chủ đích trọn chuỗi che và mở line vẫn chờ log. |
| Điều khiển PWM thực, giám sát no-pulse, dừng và phục hồi trên xe | HARDWARE_TEST_PENDING. Firmware cho giá kê đã build và chưa được nạp tự động. |

Lượt giá kê trên Pi với boot ID `5A2A9DD4` xác nhận `ARM_PWM` DONE và telemetry PWM áp dụng `[100, 106]` ở trạng thái Vision `DEGRADED`. Bộ đếm `[43, 69]` giữ nguyên trong các mẫu PWM có hiệu lực. Người vận hành xác nhận encoder tăng khi quay tay. Sau đó trạng thái chuyển `FAULT` và CLI ghi STOP DONE. Đoạn log này kết thúc trước trường lỗi cuối cùng. Một lượt trước cùng boot ID báo `LEFT_STALL`. Kết quả hiện có xác nhận đường lệnh PWM thực và ngắt lỗi, phần bánh quay và bám line vẫn chờ xác minh.

**PASS — Hai bánh quay trên giá kê với line thẳng trong trạng thái `TRACKING`.** Lượt thử lại có `CLEAR_FAULT` DONE và `ARM_PWM` DONE. PWM áp dụng ổn định `[170, 164]` trong các mẫu đang quay, encoder trái/phải tăng từ `[43, 69]` lên `[104, 129]` và `fault=NONE`. Người vận hành xác nhận bánh đã quay. Đoạn log kết thúc khi đang ARM. Dừng khi mất line, khóa khi thấy lại line và E_STOP lúc bánh đang quay vẫn chờ xác minh trong Phase 6C.

**PASS — dừng khi che line và giữ khóa khi thấy lại line trên giá kê.** Log xác nhận mất lookahead ở frame 6713, PWM dự kiến về 0, và `STOP` DONE ở frame 6714 với trạng thái `LOCKED`. Các mẫu bổ sung từ frame 8745 đến 8960 xác nhận `TRACKING` đã trở lại, PWM dự kiến `[170,164]`, PWM áp dụng `[0,0]`, encoder giữ `[216,247]` và vẫn `LOCKED`. Bộ đếm `serial_disconnects=1` và mẫu `USB_LOST` xuất hiện trước lần ARM của lượt này. Cần xác minh riêng khả năng phục hồi USB nếu lần ngắt không chủ động.

**PASS — E_STOP khi bánh đang quay trên giá kê và giữ khóa sau CLEAR_FAULT.** Trước E_STOP, PWM áp dụng `[170,164]` và hai encoder tăng. ESP32 trả `E_STOP` DONE ở frame 467. Telemetry frame 469 báo `FAULT` với lỗi `E_STOP` và PWM áp dụng `[0,0]`. Sau `CLEAR_FAULT` DONE, telemetry từ frame 655 báo `LOCKED`, `fault=NONE`, PWM `[0,0]` và bộ đếm giữ `[329,375]` dù Vision tiếp tục `TRACKING`. `serial_disconnects=0` trong đoạn log của bài này.

**PASS — gián đoạn USB khi đang ARM trên giá kê, theo thao tác thử của người vận hành.** Ở frame 213 hai bánh đang nhận PWM `[170,164]`, encoder `[349,398]`. Frame 214 báo `DISCONNECTED` với lý do `MCU session lost`. Từ frame 229, telemetry sau phục hồi báo PWM `[0,0]`, `FAULT: USB_LOST` và encoder giữ `[350,399]` dù Vision trở lại `TRACKING`. Xe không tự ARM lại. Log cho thấy trạng thái trước và sau kết nối, chưa đo độ trễ điện từ khi gián đoạn đến khi PWM xuống thấp.

**FAIL — mất phiên Serial ngoài dự kiến khi bánh quay trên giá kê.** Lượt người vận hành báo tự dừng có PWM `[170,165]` và encoder tăng trước frame 760. Vision vẫn `TRACKING`, confidence khoảng 0,978 khi Pi báo `MCU session lost`. Telemetry ở frame 776 xác nhận `USB_LOST`, PWM `[0,0]` và cùng boot ID `5A2A9DD4`. Dừng an toàn đã có bằng chứng. Cần đối chiếu kernel log Pi với lần báo mất kết nối của firmware để phân biệt ngắt USB cấp hệ điều hành với tín hiệu hiện diện USB thoáng qua. Lượt này chưa xác minh hết lease hay mất heartbeat khi giữ cáp.

Kernel Pi ghi nhận thiết bị USB Espressif `303a:1001` tại `1-1.3` mất kết nối nhiều lần rồi đăng ký lại `ttyACM0`. Hai sự kiện cuối chuyển device number 25 → 26 và 26 → 27. `vcgencmd get_throttled` báo `0x0`. Log CLI cũ chỉ có frame ID nên chưa thể ghép chính xác từng lần `USB_LOST` với thời gian kernel. CLI Phase 6 đã bổ sung giờ có múi giờ và thời gian monotonic cho đối chứng motor tắt và motor chạy trên giá kê.

Lượt đối chứng có dấu thời gian ghi `MCU session lost` lúc 03:14:07,319 theo giờ Pi, rồi `USB_LOST` và PWM `[0,0]` ở 03:14:07,819. Vision vẫn `TRACKING` và boot ID giữ `5A2A9DD4`. Người vận hành theo dõi kernel cùng lượt và không thấy USB đăng ký lại. Tín hiệu hiện diện USB dựa trên SOF có thể mất thoáng qua trước khi Linux báo tháo thiết bị.

Firmware giá kê `6.0.1-pwm-lifted` thêm cửa sổ 30 ms cho mất SOF liên tục khi ARM. Trong lúc mất SOF, firmware ngừng đọc lệnh USB và giữ tick của lease, heartbeat, encoder và watchdog. Khi đạt 30 ms, firmware ngắt phiên và PWM. UART0 ghi bộ đếm `armed_recovered` và `disconnects`. Firmware Phase 5 vẫn ngắt tức thời khi đã ARM. UART0 và kernel Pi vẫn cần được đối chiếu khi thử bản mới. **HARDWARE_TEST_PENDING** cho độ ổn định lúc motor chạy với 6.0.1.

**PASS trên host:** kiểm thử SOF phục hồi dưới 30 ms, mất SOF tới giới hạn, phục hồi quá hạn qua mốc tràn bộ đếm và hành vi mặc định Phase 5. `scripts/check.py` và firmware host tests đạt. Build `n8r2`, `n8r2_serial_bench` và `n8r2_pwm_lifted` đạt. Chưa nạp bản 6.0.1.

Lượt giá kê có boot ID `8D1BC3FA` ghi `TRACKING` với PWM áp dụng `[140,170]`. Từ frame 2538 đến 2568, encoder trái đứng ở 0 trong khi encoder phải tăng từ 12 lên 29. Tại frame 2588, ESP32 báo `LEFT_STALL` và PWM hai bánh bằng 0. Lượt này không ghi gián đoạn Serial. Dữ liệu trước đó có hai bánh quay ở PWM `[170,164]`. Kết quả phù hợp với ngưỡng khởi động khác nhau giữa hai bánh trong cấu hình thử, cần đối chiếu với vị trí line, điện áp tải và tín hiệu encoder.

Lượt tiếp theo trên cùng boot ID ghi PWM áp dụng `[162,170]` khi `TRACKING`. Sau ARM, encoder trái vẫn 0 và encoder phải tăng từ 46 lên 76 trong khoảng hai giây. Đoạn log có `serial_disconnects=0` và chưa có mẫu kết thúc lượt. Mẫu này bổ sung bằng chứng bánh trái không phát xung ở duty 162 với cấu hình thử.

Người vận hành duyệt nâng PWM Phase 6. CLI 6C dùng mức cơ bản 190 và trần 200 qua HELLO `ol=2,pwm_max=200`. `6.0.2-pwm-lifted` áp dụng trần 200 tại MCU; firmware Phase 4/5 giữ cấu hình riêng. PASS trên host cho PWM 200, từ chối 201, bão hòa đồng thời, khóa giao thức sai phiên bản/trần và cơ chế dừng hiện có. Cả bốn cấu hình ESP32-S3 build đạt. Chưa xác minh khả năng khởi động ở mức mới hoặc khi có tải.

**PASS — hết lease khi tạm dừng tiến trình Pi trên giá kê.** Các mẫu trước lúc ngắt lệnh ghi PWM áp dụng `[185,195]` và hai bộ đếm encoder tăng liên tục. Frame 2054 lúc 03:43:22,813 theo giờ Pi báo `FAULT: LEASE_EXPIRED`, PWM `[0,0]`, `lease_ms=0` và `serial_disconnects=0`. Các mẫu kế tiếp vẫn `TRACKING`, giữ `FAULT`, PWM 0 và bộ đếm `[1525,2182]`. Người vận hành xác nhận bánh dừng. Kết quả xác nhận cơ chế hết lease độc lập trên ESP32, chưa đo độ trễ dừng bằng thiết bị đo.

**PASS — ổn định USB tối thiểu 30 giây khi bánh quay trên giá kê với trần mới.** Trước phép thử hết lease, các mẫu từ 23,930 đến 72,521 giây ghi PWM áp dụng `[185,195]`, encoder tăng từ `[295,423]` lên `[1513,2165]`, và `serial_disconnects=0`. Khoảng quan sát là 48,591 giây. Kết quả này áp dụng cho lượt giá kê với `pwm_max=200`.

**PASS — phục hồi Serial và giữ khóa sau reset ESP32.** Boot ID đổi từ `F18ED0A3` sang `68762B64`. Pi báo mất kết nối ở 14,103 giây và trở lại `LOCKED` với boot ID mới ở 14,933 giây, cách 0,830 giây. Sau khi nối lại, PWM áp dụng `[0,0]`, lease 0 và encoder `[0,0]` trong các mẫu, dù Vision vẫn `TRACKING`. `operator_reply` còn hiển thị lệnh ARM từ phiên cũ; trạng thái phiên mới ở `LOCKED` và sequence 1. Đoạn trích được lọc theo PWM bằng 0 nên chưa kèm mẫu PWM khác 0 trước reset để chốt riêng bài dừng khi đang quay.

**PASS theo xác nhận người vận hành — bánh dừng khi bấm reset ESP32 trên giá kê.** Log bổ sung xác nhận phục hồi và giữ khóa như trên. Chưa có mẫu PWM khác 0 trước reset trong đoạn trích đã lưu vào báo cáo hoặc số đo độ trễ ENA/ENB.

**PASS theo xác nhận người vận hành — công tắc cắt nguồn motor riêng trên giá kê.** Người vận hành xác nhận bài cắt nguồn motor khi bánh đang quay và giữ khóa khi cấp lại nguồn đạt. Chưa kèm mẫu telemetry sau khi cấp lại tải hoặc số đo độ trễ dừng.

**PASS cho trạng thái khởi động lại ứng dụng Pi.** Đoạn log sau khi mở lại Phase 6 với boot ID MCU `68762B64` cho thấy Vision `TRACKING`, Serial `LOCKED` và PWM thực `[0,0]` đến khi người vận hành chủ động nhập `ARM PWM LIFTED` ở frame 154. Sau ARM, PWM áp dụng `[187,193]`. Lượt bị ngắt bằng Ctrl+C sau đó, nên chưa đạt đủ 30 giây quan sát ở trạng thái khóa. Chưa có mẫu telemetry sau Ctrl+C trong đoạn trích.

**PASS theo xác nhận người vận hành — các mục 1–4 của checklist tiếp theo.** Người vận hành chốt: ứng dụng khởi động lại và giữ khóa, dừng khi mất xung encoder, mất heartbeat độc lập, và frame camera cũ hoặc luồng không cập nhật. Chưa kèm log riêng cho các lượt xác nhận này. Bài 5 còn cần đối chiếu vi sai hai phía và PWM một bánh bằng 0 trên giá kê.

Tool `scripts/phase6_wheel_test.py` gửi PWM một bánh qua contract giá kê đang dùng. **PASS phần 5B trên phần cứng.** Lượt trái `[190,0]` ghi chênh lệch encoder `[85,0]`; lượt phải `[0,190]` ghi `[0,95]`. Cả hai báo `stop_confirmed=true` và `fault=NONE`. Phần 5A cần mẫu `applied_pwm` trong hai cảnh line lệch hoặc cua trái/phải để đối chiếu vi sai hai hướng. Chạy trên mặt đất vẫn là `HARDWARE_TEST_PENDING`.

Phần 5A lượt có boot ID `68762B64` ghi PWM `[158,200]`, encoder trái giữ 128 trong khi encoder phải tăng, sau đó `LEFT_STALL` và PWM thực về 0. Sau yêu cầu người vận hành, planner chuyển tối thiểu các PWM dương của cảnh đủ điều kiện bám line lên 170 và giới hạn 200, giữ thứ tự hai bánh và PWM 0. Ví dụ cặp trên đổi thành `[170,200]`. Vision giảm tốc dưới ngưỡng mới yêu cầu STOP. Chưa nghiệm thu độ bám cua hoặc việc bánh trái tự khởi động tại ngưỡng mới trên giá kê.

**PASS phần 5A — vi sai hai hướng trên giá kê sau khi đặt sàn PWM 170.** Khi lookahead lệch trái, 13 mẫu đang ARM ghi PWM áp dụng `[172,200]` và cả hai encoder tăng. Khi lookahead lệch phải, 7 mẫu ghi `[195,185]` và cả hai encoder tăng. Các mẫu này báo `fault=NONE` và `serial_disconnects=0`. Cảnh `DEGRADED` dưới sàn ghi `degraded_pwm_below_floor` với PWM `[0,0]`. Sau STOP cuối, xe về `LOCKED` và PWM thực `[0,0]`. Bằng chứng này chốt bài vi sai trên giá kê. Độ bám cua khi đặt xe xuống đường vẫn chờ kiểm thử thực địa.

**PASS trên host — mở chế độ thử thực địa có thời hạn.** Người vận hành duyệt mở FIELD. Firmware riêng `6.0.3-pwm-field` và Pi kiểm tra khớp capability `field=1`, xác nhận `ARM PWM FIELD` và khóa khi hết hạn 2 giây trên MCU dù PWM và heartbeat tiếp tục được gửi. Host test xác nhận firmware thực địa bác xác nhận LIFTED, CLI FIELD từ chối firmware giá kê, và MCU cưỡng chế PWM 0 khi `FIELD_LIMIT`. Build `n8r2_pwm_field` và `n8r2_pwm_lifted` đạt. **HARDWARE_TEST_PENDING** cho xe chạy trên mặt đất. Không có firmware được nạp tự động.

**Lượt thử FIELD đầu trên mặt đất — xác nhận chuyển động và STOP khi mất lookahead.** Đoạn log cung cấp hai lần chạy. Lần đầu in `run_complete` gần 2 giây sau `ARM_PWM` DONE, nên log này chưa tách được tác động của giới hạn FIELD với thời điểm CLI đóng. Lần sau, tại frame 308 và khoảng 0,780 giây sau ARM DONE, Vision vẫn `TRACKING` nhưng `lookahead=null`, lý do dừng `lookahead_unavailable`. Frame 309 ghi STOP DONE và `LOCKED`. Từ frame 340 PWM áp dụng bằng 0, còn Pi đã xác định lại được lookahead. Hai encoder tăng từ `[58,66]` lên `[71,81]`, fault NONE và không rớt Serial. Chưa chốt độ bám thẳng hoặc thời gian chạy thực địa đủ 2 giây.

Ảnh preview tại vị trí xe dừng, frame 628, cho thấy lookahead đã có lại ở khoảng `[-0,009; 0,190]` m, Vision/PATH `TRACKING`, xe vẫn `LOCKED` và PWM thực `[0,0]`. Mặt nạ có rãnh đen ở phần line phản sáng gần vùng lookahead. Đây là dấu hiệu cần đối chiếu với frame cụ thể có `lookahead_unavailable`, chưa xác định phản sáng là nguyên nhân. Profile metric dùng bán kính cố định 0,19 m và chỉ nhận giao điểm nằm trong vùng hình học có quan sát.

Đối chứng offline 41 PNG thật ở gá 200 mm, gồm 22 ảnh cua, cho thấy lookahead 0,185 m có điểm hợp lệ ở 21/22 ảnh cua, còn 0,190 m và 0,200 m đều đạt 22/22. Cả ba có điểm hợp lệ ở 29/41 ảnh và trả STOP cho ảnh mất line hoàn toàn. Với offset ngang cố định -0,009 m như ảnh preview, homography chiếu bán kính 0,185/0,190/0,200 m lần lượt đến hàng ảnh xấp xỉ 117/105/81 ở khung 320×240. Kết quả tĩnh chưa thay thế đối chứng tại vị trí xe vừa dừng. CLI thêm tùy chọn `--lookahead-m` cho MOCK và DRY_RUN để không đổi giá trị chạy thật trước khi xác minh.

Các kết quả host xác nhận bộ lập lệnh và giao diện trong môi trường thử. Mô hình PWM không dự đoán vận tốc thực, xung encoder theo PWM hay ngưỡng thắng ma sát của hai bánh. Vector và bài firmware mock bao phủ cả profile Phase 5 và chế độ PWM Phase 6C đã duyệt.

[Kiến trúc và contract](PHASE6_AUTONOMOUS_LINE_FOLLOWING.md) · [Checklist nghiệm thu trên Pi](PHASE6_HARDWARE_VALIDATION.md).
