# Thiết kế điều hướng S3

Phase 2A chỉ triển khai bộ phân loại line cho chẩn đoán. Phase 2B sẽ bổ sung mô hình và điều khiển. Dữ liệu geometry lấy từ [hồ sơ phần cứng](HARDWARE_PROFILE.md).

## Mô hình differential drive

Dùng khoảng cách tâm bánh `W = 130 mm`, đường kính bánh `65 mm` và lookahead `L = 100 mm`. Với tốc độ bánh có dấu theo quy ước điều khiển, tính bằng mm/s:

```text
v = (vR + vL) / 2
omega = (vR - vL) / W
vL = v - omega * W / 2
vR = v + omega * W / 2
```

`omega` tính bằng rad/s. Phase 2B đưa các công thức vào `DifferentialDriveKinematics`. PWM cho biết đầu ra điều khiển. Encoder một kênh cung cấp độ lớn số xung. Chiều từ lệnh chỉ là chiều dự kiến, đặc biệt trong đảo chiều và trượt.

## Hình học cua

Ở trường hợp xe nằm tiếp tuyến trên cung R = 250 mm, độ lệch lý thuyết tại hàng mắt là `e = R - sqrt(R² - L²)`. Với lookahead hiện tại **100 mm**, `e ≈ 20,871 mm`. Mốc so sánh lịch sử L = 200 mm cho 100 mm. Độ lệch giảm **79,13%** theo mô hình, chưa đo trên tuyến thật. R = 250 mm là tham chiếu cơ khí. Bộ điều khiển sẽ dùng tín hiệu line và giới hạn vận hành để xử lý nhiều bán kính.

## Luồng điều khiển dự kiến

1. LineFilter chuẩn hóa polarity và lọc nhiễu theo thời gian. LinePatternClassifier phân biệt vệt liên tục, quan sát kém, mẫu rời và ứng viên marker.
2. PID dùng `dt` thực, lọc đạo hàm, chống windup, saturation, giới hạn tốc độ thay đổi đầu ra và reset khi đổi trạng thái. Hệ số cần đo và hiệu chuẩn.
3. AdaptiveSpeedController giảm tốc khi lệch hoặc vào cua, giới hạn gia tốc khi về đường thẳng. NavigationController điều phối trạng thái, giao mẫu marker cho StationDetector độc lập.
4. LineRecoveryController tìm lại line trong giới hạn thời gian và quãng đường. Hết giới hạn hoặc dữ liệu không tin cậy thì dừng theo lớp an toàn.
5. SpeedController dùng feedforward cộng PI, có chống windup và giới hạn gia tốc. Hybrid encoder kết hợp chu kỳ cạnh, cửa sổ xung, EMA, timeout, freshness và epoch. MotorStallDetector xét riêng từng bánh, kể cả lúc khởi động, cua, đảo chiều và dừng. [Hiệu chuẩn encoder](ENCODER_CALIBRATION.md)
