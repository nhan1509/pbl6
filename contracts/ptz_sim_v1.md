# PTZ_SIM v1

Profile mô phỏng riêng cho Phase 9.1. Không gửi các frame này đến cổng USB trên xe.
Không thay đổi HELLO, heartbeat, cache hay tập lệnh của MotionLink và Uno.

## Khung và phiên

Dùng [codec V1](../docs/serial_protocol.md), CRC16, LF và giới hạn 192 byte như cũ.
Host tạo một process cho một session gồm 16 ký tự hex. Pi sinh session mới khi khởi động lại.
Không ghép phiên, không HELLO trên pipe riêng. Mỗi lần trao đổi đưa vào tối đa một frame.
Đồng hồ ảo và bit tiêm lỗi của test harness nằm ngoài frame.

`V1|session|command_id|CMD|command_type|seq=N,ts=T[,pan=P,tilt=A,z=Z]|CRC16\n`

ID và sequence là hai uint32 dương tăng nghiêm ngặt, không wrap. Pi dùng cùng bộ đếm cho cả hai.
Timestamp ts là uint32 ms từ đầu mô phỏng, dùng để đối chiếu log. Timeout dùng đồng hồ của controller.
Thứ tự trường cố định, chỉ chấp nhận số nguyên thập phân không dấu. Không có tham số bổ sung ngoài bảng.
Frame sai CRC, sai session hoặc sai kind bị bỏ qua. Sau khi đọc được seq và ts, endpoint giữ hai
giá trị lớn nhất đã xử lý, kể cả lệnh bị từ chối nghiệp vụ. ID hoặc seq cũ trả ERR/STALE.
Không chạy lại hay tự retry. Tạo phiên mới trước khi hết bộ đếm.

| Lệnh | Tham số sau ts | Kết quả |
| --- | --- | --- |
| PTZ_HOME | Không | ACK khi vào HOMING, DONE ở READY |
| PTZ_MOVE | pan,tilt,z | ACK rồi EVENT và DONE khi đã xác nhận |
| PTZ_PRESET | pan,tilt,z | Pi tra tên trong JSON và gửi tọa độ như MOVE |
| PTZ_STATUS | Không | ACK và DONE với trạng thái hiện tại, gia hạn liên lạc |
| PTZ_STOP | Không | Hủy chuyển động, mất mốc Z, giữ nguyên lỗi đã chốt |
| PTZ_ESTOP | Không | Hủy chuyển động, chốt ESTOP ngay cả khi đang FAULT |
| PTZ_CLEAR_FAULT | Không | Chỉ khi đang chốt lỗi và đầu vào an toàn, về UNHOMED |

Pan và tilt 0–180 độ mô phỏng, Z 0–200 mm. Không có vị trí vật lý nào được xác minh.
Preset HOME chỉ là tọa độ. Chỉ PTZ_HOME thiết lập mốc.

## Phản hồi

`V1|session|command_id|kind|command_type|accepted=B,state=S,source=SIM,pan=P,tilt=A,z=Z,min=L,max=H,error=E|CRC16\n`

- kind ACK xác nhận tiếp nhận, DONE xác nhận hoàn tất. Cả hai có accepted=1.
- ERR với accepted=0 từ chối lệnh. ERR với accepted=1 kết thúc lệnh đã nhận do lỗi hay bị ngắt.
- EVENT dùng tên POSITION_REACHED, cùng session và ID lệnh di chuyển. Pi cần cả EVENT và DONE đúng ID, trạng thái và tọa độ đích. Không dùng ACK hoặc STATUS đơn lẻ để chụp.
- min/max là bit mô phỏng. NONE biểu thị không có lỗi. DONE của STATUS, STOP hoặc ESTOP có thể báo lỗi đang chốt dù bản thân lệnh thành công.
- Lỗi đầu vào gồm SCHEMA, RANGE, UNKNOWN, STALE, STATE, BUSY, UNSAFE. Lỗi thực thi gồm STOPPED, ESTOP, HARDWARE, LIMIT, CONTRADICTORY, LINK_LOST, TIMEOUT.

Pi chờ tối đa 300 ms thực cho mỗi exchange. Mất ACK, sai phiên hoặc hỏng frame chốt LINK_LOST trên Pi.
Khởi tạo lại backend và client, sau đó home lại. Trong chuyển động Pi gửi STATUS mỗi 20 ms ảo,
chờ tối đa 2200 ms ảo cho DONE rồi gửi STOP và báo lỗi. Controller kiểm tra mất liên lạc ở 350 ms,
chuyển động quá hạn ở 2000 ms. Khi test mất kết nối, gọi step với thời gian tăng và không có frame.
Đồng hồ ảo chỉ chạy khi host gọi step, không bảo vệ thiết bị ngoài đời.

[Vector hai chiều](../tests/contract/ptz_sim_v1.tsv) dùng cùng một phiên theo thứ tự dòng.
Cột đầu là ms ảo, tiếp theo là CMD và từng phản hồi theo thứ tự, bỏ LF cuối mỗi frame.
Test Python khôi phục LF, kiểm tra codec hai chiều và so sánh từng byte do C++ phát ra.
