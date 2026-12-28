#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/pbl6-vision-phase5"
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
line_profile=edge/config/usb_webcam_jieli.json
plant=/dev/v4l/by-id/usb-046d_Brio_100_2443APP9EZ18-video-index0
pose_args=(--ptz-hold-pose)
for option in "$@"; do
    case "$option" in
        --ptz-hold-pose|--allow-ptz-encoder-drift|--mock-healthy|--allow-missing-start) pose_args+=("$option") ;;
        *) echo "Unsupported option: $option" >&2; exit 2 ;;
    esac
done

"$py" - "$line_profile" <<'PY'
import json
import sys
from pathlib import Path

profile = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if profile.get("calibration_verified") is not True:
    raise SystemExit("Jieli ground calibration pending. Use scripts/usb_camera_test.py for preview.")
PY

web_config="$HOME/.config/pbl6-web"
web_token_file="$web_config/command.token"
last_stop_file="$web_config/last_stop.json"
mkdir -p "$web_config"
chmod 700 "$web_config"
if [[ ! -s "$web_token_file" ]]; then
    umask 077
    "$py" -c 'import secrets; print(secrets.token_urlsafe(24))' > "$web_token_file.tmp"
    mv "$web_token_file.tmp" "$web_token_file"
fi
chmod 600 "$web_token_file"

exec 9>"$HOME/.pbl6-web-mission.lock"
flock -n 9 || exit 1
while true; do
    run="$HOME/pbl6-web-field-$(date +%Y%m%d-%H%M%S)"
    mkfifo "$run.stdin"
    exec 3<>"$run.stdin"
    echo "Mission log: $run.log"
    "$py" -u scripts/phase8_mission.py --mode AUTONOMOUS_FIELD \
        --experimental-wheel-map "$HOME/experimental-wheel-map.json" \
        --usb-profile "$line_profile" --serial-port "$port" --ptz-camera-device "$plant" \
        --leaf-model edge/models/A00_int8_640ct.onnx --leaf-confidence 0.25 \
        --output "$run" --web-host 0.0.0.0 --web-port 8081 --web-token-file "$web_token_file" \
        --last-stop-file "$last_stop_file" \
        "${pose_args[@]}" <&3 >"$run.log" 2>&1 || true
    exec 3<&-
    if ! "$py" - "$run.log" <<'PY'
import json
import sys

confirmed = False
with open(sys.argv[1], encoding='utf-8') as log:
    for line in log:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get('event') == 'mission_terminal_stop':
            confirmed = record.get('stop_confirmed') is True and record.get('pwm_zero') is True
raise SystemExit(0 if confirmed else 1)
PY
    then
        echo 'Mission stop was not confirmed; supervisor stopped.'
        exit 1
    fi
    sleep 2
done
