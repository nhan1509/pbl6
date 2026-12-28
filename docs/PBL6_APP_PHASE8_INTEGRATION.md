> Retired: this app bridge deployment path has been removed. Field mission control now uses the Pi web interface documented in [web/README.md](../web/README.md); its commands still pass through MissionManager and the existing interlocks. The notes below are historical.

﻿# PBL6 App ↔ Phase 8 Mission Bridge

## Boundary

`edge/src/pbl6_edge/mission/app_bridge.py` is an optional authenticated HTTP
adapter. It does not own camera, PTZ, Serial, or motion. `phase8_mission.py`
continues to own MissionManager; all accepted mission commands pass through
that state machine and the existing SerialService/MotorCommandArbiter path.
HTTP runs on one worker thread with bounded queues so backend timeouts do not
block the frame/Serial loop.

## Supported app commands

| App command | Phase 8 action | Completion condition |
| --- | --- | --- |
| `BAT_DAU_CHUYEN` | `START` | Mission reaches END and observed S01…SNN equals requested route |
| `TAM_DUNG` | `PAUSE` | Mission reports `PAUSED` after MissionManager STOP handling |
| `TIEP_TUC` | `RESUME` | Mission leaves `PAUSED` through existing precheck/ARM flow |
| `DUNG` | `ABORT` at current position | Mission reports `ABORTED` |

The app route values `tram_01,tram_02,…` and Phase 8 names `S01,S02,…` are normalized by the bridge. Routes must be sequential from station 1 because the current MissionManager follows all observed markers and cannot selectively skip or drive to a named station. `HUY_VA_VE` is rejected because return-to-START is not implemented.
Manual PTZ commands (`home`, `tu_the`, `chup`, `quet`, `DAT_Z_QUET`) are also
rejected by this bridge. Phase 9 station work remains the verified automatic
StationPTZTask sequence. A rejected command is reported to the app and never
reaches Serial.

## Status mapping

The bridge maps fresh Phase 8 camera, encoder, Serial telemetry, mission, and
PTZ evidence into the app's `/api/robot` payload. `held`/`quiet` are true only
with fresh Serial telemetry, `LOCKED`, no fault, and PWM `[0,0]`. `goc_z_da_xac_nhan`
is true only when the Phase 9 task has a fresh `ready_for_drive` indication
from the PTZ status/limit inputs. Encoder, sonar, line sensors, and Z height
are not fabricated. App `xe_san_sang` requires all of: fresh camera, encoder,
Serial telemetry, stopped ESP32, confirmed Z reference, and no fault.

The inspection webcam is distinct from the Brio line camera. Phase 9 station
photos and app live frames use the same `StationCapture` camera lock, so they
cannot open the inspection webcam concurrently. Live frames are captured only
after `/api/live/yeu_cau` reports an active viewer and are capped at 640×480,
300 KB JPEG.
Phase 9 captures remain local during navigation. Only after END is confirmed
does the Pi run A00 inference sequentially, then upload each original PNG and
detection metadata to `/api/ket_qua`, attached to the app mission. The app's
detection detail draws returned bounding boxes over the image. Empty
detections mean the model returned no class above the configured confidence;
this is not a clinical guarantee.

Mission Start requires explicitly confirmed integer Tilt (0..180 degrees) and
Z (0..150 mm). Odd stations capture Pan 0 then 180; even stations capture 180
then 0. The model uses ONNX Runtime CPU, 640 square letterbox preprocessing,
and confidence 0.25 by default. Detection runs only after END, never in the
camera/Serial control loop.

## Pi config and launch

Place the app backend's device config at
`~/.config/pbl6-app/bridge.json` on the Pi with mode `0600`. Set its
`backend_url` to the laptop address reachable from the Pi, keep `api_key`
private, and pass the file with `--app-config`. Use the current API device key;
do not reuse old branch credentials. Backend startup and the Pi's
`/api/live/yeu_cau` response can be checked without issuing a motion command:

```bash
"$py" scripts/check_app_backend.py --config "$HOME/.config/pbl6-app/bridge.json"
```

The Pi deployment helper `scripts/deploy_app_bridge_pi.sh` performs extraction,
syntax check, API authentication check, and confirms the config file mode.

Example no-motion integration run (dry run, no app mission START):

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
out="$HOME/pbl6-app-bridge-dry-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase8_mission.py \
  --mode AUTONOMOUS_DRY_RUN \
  --experimental-wheel-map edge/config/experimental_wheel_map_loaded.json \
  --serial-port "$port" --output "$out" --no-web \
  --app-config "$HOME/.config/pbl6-app/bridge.json"
```

This mode cannot move the vehicle. It is suitable for confirming Pi registration,
status heartbeat, and safe rejection of a start request when PTZ/Z readiness is
not proven. A real mission still requires the existing physical preconditions,
the Phase 9 inspection camera device, and an operator-started FIELD invocation.

## Remaining compatibility gaps

- Manual homing, ad-hoc PTZ pose/capture/scan, direct station selection, and
  automatic return-to-START need explicit Phase 9/MissionManager workflows.
- App start uses an ordered list of station IDs; only sequential S01…SNN maps
  to the current automatic marker route.
- The phone's debug build must use the laptop backend address reachable from
  that phone. On this Windows Internet Connection Sharing setup, use
  `http://192.168.137.1:8000`; build Flutter with
  `--dart-define=API_BASE_URL=http://192.168.137.1:8000`. The Android debug
  network-security allowlist includes this address. Production builds still
  require HTTPS.
- This adapter does not change or flash firmware. Serial V1 capability/profile
  validation stays in SerialService and firmware.


