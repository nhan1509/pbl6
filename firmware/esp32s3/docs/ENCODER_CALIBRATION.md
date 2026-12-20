# Kiểm tra và hiệu chuẩn encoder

Hai PCNT độc lập đếm cạnh lên ở GPIO39/40, không có chiều quay đo trực tiếp. PPR danh nghĩa tại bánh là 20. Với đường kính 65 mm, một vòng danh nghĩa là 204,2035 mm, mỗi cạnh 10,2102 mm.

## Đo bench Phase 2A

1. Ổn định xe, tháo nguồn motor và kê bánh. Kiểm tra điện áp encoder trước khi đấu GPIO. Mở bench qua UART0.
2. Đánh dấu vị trí trên bánh. Khi cả hai bánh đứng yên và motor DISARM, chờ ít nhất 500 ms rồi gửi `ENCODER_RESET STILL`. Lệnh đặt lại mốc hiển thị cho hai bên, giữ `total_left/right` của PCNT.
3. Quay riêng một bánh đúng số vòng đo được, chậm và đều. Dừng hẳn rồi gửi `ENCODER_READ`. Ghi `run_left/right`, chiều quay quan sát, số vòng và cờ lỗi. Thử lặp cả hai bên và hai chiều. `ENCODER_MONITOR ON`/ `OFF` có thể dùng để xem khi quay bằng tay.
4. Tính PPR thực `Δxung / số vòng`. Để đo quãng đường hiệu dụng, ghi `quãng đường đã đo / Δxung` cho từng bánh trong điều kiện tải kiểm soát. So với danh nghĩa, lưu từng bên riêng. Phase 2A chưa cấp record NVS.
5. Một phép kiểm tra riêng bằng nguồn xung 3,3 V có thể đẩy mỗi PCNT qua 32767 cạnh và đối chiếu kết quả. `UNAVAILABLE` hoặc `COUNTER_EXHAUSTED` yêu cầu dừng phép đo và lưu log. Dùng reset bo để bắt đầu lại epoch phần cứng sau khi xử lý nguyên nhân.

Không thấy xung trong một cửa sổ 10 ms có thể xảy ra bình thường với 20 PPR. Điều khiển tốc độ Phase 2B sẽ kết hợp PCNT dài cửa sổ và timestamp cạnh, lọc EMA, tuổi dữ liệu và timeout. Stall phải xem target, PWM đang cấp, thời gian từ lúc khởi động/cạnh cuối, cua, đảo chiều và trạng thái dừng. Con số danh nghĩa trên console là quãng đường cộng dồn từ mốc và không có dấu chiều.
