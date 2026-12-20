# Pinout baseline
ESP32 WROOM-32: L298N ENA/IN1/IN2=25/26/27; ENB/IN3/IN4=33/18/19. Line L2/L1/R1/R2=16/17/21/32. Sonar FRONT=23/34, LEFT=22/35, RIGHT=13/14 (TRIG/ECHO). Encoder trái/phải=36/39 (một kênh, input-only, pull-up ngoài nếu cần). GPIO4 dự phòng; UART0 1/3 dành USB; tránh 0/2/5/12/15 và flash 6–11.
Uno: pan D9, tilt D10, ULN2003 D4–D7 giả định 28BYJ-48, limit dưới/trên D2/D3, LED D13. D0/D1 USB. Driver Z và khả năng giữ tải cần xác minh; limit NC đề xuất, phát hiện đứt dây.
Nguồn: GND chung cho tín hiệu; ECHO và mọi output 5V phải hạ mức 3.3V; không nối pin vào 5V L298N; nguồn PTZ riêng đủ dòng, không backfeed USB. ENA/ENB pull-down ngoài, tháo jumper PWM. Pi nguồn 5.1V đủ tải USB; kiểm tra dòng.
Line: xem contracts/navigation.yaml; đo pitch và encoder trước chạy. Vạch đen mờ phải kiểm tra IR trên bạt. Không chạy nếu chưa hiệu chuẩn.
