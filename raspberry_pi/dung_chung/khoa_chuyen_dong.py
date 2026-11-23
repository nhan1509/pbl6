"""Điều kiện bảo vệ phụ; không tự quyết định dừng hay đổi tuyến."""


class KhoaChuyenDong:
    def __init__(self, xe):
        self.xe = xe
        self.bi_huy = lambda: False

    def kiem_tra(self):
        if self.bi_huy():
            raise RuntimeError("Tác vụ bị hủy")
        if not self.xe.da_khoa():
            raise RuntimeError("Chưa xác nhận bánh dừng/khóa")
