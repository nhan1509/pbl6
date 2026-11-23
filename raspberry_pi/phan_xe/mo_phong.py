"""CHỈ mô phỏng để test, không điều khiển chân motor."""

import time
from ..dung_chung.kieu_du_lieu import SuKien


class XeMoPhong:
    def __init__(self, phat):
        self.phat = phat
        self.pending = None
        self.khoa = True

    def dung(self, ma):
        self.khoa = True
        self.pending = (time.monotonic() + 0.05, SuKien(ma, "DA_DUNG"))

    def di_den(self, ma, tram):
        self.khoa = False
        self.pending = (time.monotonic() + 0.2, SuKien(ma, "DEN_TRAM", tram))

    def ve(self, ma):
        self.khoa = False
        self.pending = (time.monotonic() + 0.2, SuKien(ma, "DA_VE"))

    def den_end(self, ma):
        self.khoa=False
        self.pending=(time.monotonic()+0.1,SuKien(ma,'DEN_END'))

    def da_khoa(self):
        return self.khoa

    def cap_nhat(self):
        if self.pending and time.monotonic() >= self.pending[0]:
            ev = self.pending[1]
            self.pending = None
            self.khoa = True
            self.phat(ev)

    def close(self):
        self.pending = None
        self.khoa = True
