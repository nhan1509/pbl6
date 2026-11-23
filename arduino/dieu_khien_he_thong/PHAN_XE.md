# Uno chỉ điều khiển cụm camera

Bánh xe, encoder và cảm biến bám line thuộc ESP32. Không thêm module bánh vào Uno.
Uno dùng hai servo SG90 D2/D3 và ULN2003 D4/D7/D11/D12 để điều khiển 28BYJ-48 5V.
Pi quản lý hai kết nối USB Serial riêng cho ESP32 và Uno.
`dong_co_xe.h` là khai báo di sản, không được gọi hoặc include trong firmware hiện tại.
Xem `HUONG_DAN_SUA_UNO_ULN2003.md` ở gốc project để đấu dây và thử.
