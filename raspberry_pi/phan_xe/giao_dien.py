"""BẠN LÀM XE triển khai. Không code thuật toán xe trong bộ điều phối.
Phương thức nhận việc và trả về sớm; báo SuKien qua callback phát sự kiện.
Tất cả quyền ra lệnh motor đi qua quản lý Uno chung; không mở Serial lần hai.
"""

from typing import Protocol


class GiaoDienXe(Protocol):
    def dung(self, ma: str) -> None:
        """Giảm tốc/dừng + khóa PWM. Báo DA_DUNG đúng ma sau xác nhận thị giác ổn định."""
        ...

    def di_den(self, ma: str, tram: str) -> None:
        """Lập tuyến hợp lệ và bám line tới trạm, căn mốc/dừng/khóa; báo DEN_TRAM."""
        ...

    def ve(self, ma: str) -> None:
        """Chạy tuyến về đã biết; không tự đảo motor theo thời gian. Báo DA_VE."""
        ...

    def da_khoa(self) -> bool:
        """Trạng thái bánh dừng/khóa còn mới; False khi không chắc chắn."""
        ...

    def cap_nhat(self) -> None:
        """Cập nhật không blocking; nếu lỗi phát SuKien('', 'LOI_XE', mô tả)."""
        ...

    def close(self) -> None:
        """Yêu cầu dừng, giải phóng tài nguyên của riêng phần xe."""
        ...
