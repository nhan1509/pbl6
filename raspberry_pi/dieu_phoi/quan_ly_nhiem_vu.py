"""Chỉ giữ tiến độ chuyến; không gửi motor, không gọi YOLO."""


class NhiemVu:
    def __init__(self):
        self.tram = []
        self.vi_tri = 0
        self.ma_chuyen = None

    def bat_dau(self, ma, tram):
        if (
            not isinstance(tram, list)
            or not tram
            or len(tram) > 200
            or not all(isinstance(t, str) and 0 < len(t) < 80 for t in tram)
        ):
            raise ValueError("Cần danh sách 1..200 mã trạm")
        self.tram = list(tram)
        self.vi_tri = 0
        self.ma_chuyen = ma

    def hien_tai(self):
        return self.tram[self.vi_tri] if self.vi_tri < len(self.tram) else None

    def huy(self):
        self.tram = []
        self.vi_tri = 0
        self.ma_chuyen = None
