# Cấu hình edge

`.env.example` mô tả các biến môi trường. Truyền bằng shell hoặc systemd EnvironmentFile. Tệp JSON tùy chọn qua `--config` dùng các khóa `mode`, `esp_port`, `uno_port`, `camera_device`, `model_path`. Biến môi trường ưu tiên hơn JSON.

`contracts/navigation.yaml` là nguồn thông số hiệu chuẩn giai đoạn 3. Giá trị null phải được xác minh trước khi có chế độ chuyển động.
