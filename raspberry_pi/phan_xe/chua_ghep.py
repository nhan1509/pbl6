"""Thay bằng triển khai GiaoDienXe của bạn kia. Không giả lập xe thật đã dừng."""


class XeChuaGhep:
    def __init__(self, *args):
        pass

    def dung(self, ma):
        raise RuntimeError("Chưa ghép module xe thật; không xác nhận dừng")

    def di_den(self, ma, tram):
        raise RuntimeError("Bạn làm xe phải triển khai di_den")

    def ve(self, ma):
        raise RuntimeError("Bạn làm xe phải triển khai tuyến về")

    def da_khoa(self):
        return False

    def cap_nhat(self):
        pass

    def close(self):
        pass
