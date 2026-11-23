from ..dung_chung.kieu_du_lieu import Lenh


def giai_ma(job):
    x = job["lenh"]
    return Lenh(job["id"], x["loai"], {k: v for k, v in x.items() if k != "loai"})
