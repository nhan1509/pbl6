"""Muốn thay quyền nhận lệnh: sửa tại đây."""

from .trang_thai import TrangThai as T

KHAN = {"TAM_DUNG", "HUY_VA_VE", "DUNG"}
CAMERA = {"home": "home", "tu_the": "tu_the", "chup": "chup", "quet": "quet"}
LENH_HOP_LE = KHAN | set(CAMERA) | {"BAT_DAU_CHUYEN", "DI_DEN_TRAM", "TIEP_TUC"}


def kiem_tra(lenh, state):
    if lenh.loai not in LENH_HOP_LE:
        raise ValueError("Lệnh không hỗ trợ")
    if lenh.loai in KHAN:
        return
    if state == T.LOI:
        raise ValueError("Đang lỗi: kiểm tra và khởi động lại, không tự resume")
    if state in {T.DANG_DUNG, T.DANG_CAMERA}:
        raise ValueError("Đang xử lý; chỉ nhận dừng/hủy")
    if state in {T.DANG_DI, T.DANG_DI_END, T.DANG_VE} and lenh.loai in {
        "BAT_DAU_CHUYEN",
        "DI_DEN_TRAM",
        "TIEP_TUC",
    }:
        raise ValueError("Tạm dừng trước khi đổi tuyến")
