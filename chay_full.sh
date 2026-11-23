#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ ! -s xe_token.txt ]]; then
    echo 'Thieu xe_token.txt trong thu muc du an.' >&2
    exit 1
fi
export XE_TOKEN="$(tr -d '\r\n' < xe_token.txt)"
python_pi="${PBL6_PYTHON:-/home/pi/Quynh_CameraBenhLa/Quynh_CameraBenhLa/.venv/bin/python}"
if [[ ! -x "$python_pi" ]]; then
    echo "Khong tim thay Python: $python_pi" >&2
    exit 1
fi
exec > >(tee -a log_chay_full.txt) 2>&1
date --iso-8601=seconds
echo 'Chay THAT du tuyen: START -> 6 tram -> END; nhan lenh Bat dau chuyen tu web.'
echo 'Nguong tram dung gia tri hien co, KHONG doi co da_hieu_chinh thanh true.'
exec "$python_pi" -u -m raspberry_pi.main --che-do xe-that --xac-nhan-start --xac-nhan-phan-cung --dung-nguong-mac-dinh "$@"
