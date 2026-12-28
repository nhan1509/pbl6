# Phase 9.1 — Hold the inspection pose across the mission

## Observed field failure

In `pbl6-app-field-20261221-064514`, the controller classified a confirmed
two-bar cluster as S01 at about 0.30 m. The operator reports that the physical
station had not yet been reached, so classification/location needs a separate
track-side check. Estimated STOP error was +17.6 mm relative to the *detected*
marker and does not establish the actual station coordinate.
The supplied SVG has START center at y=350 mm and the second S01 bar center
at y=682.5 mm, a nominal separation of 332.5 mm. A 316.5 mm recorded axle
travel cannot by itself establish a false station: the initial axle position
relative to START and the physical printed line must be measured.

Both S01 images were captured with Pan 0/180, Tilt 90 and Z 50 mm. Returning
to Z=0 by the old position command failed with `LIMIT_OR_OPEN`. Mission
stopped with `station_task_failed`. Backend heartbeat and Serial STOP were
confirmed. The new END task uses the bounded HOME sequence to approach the
MIN switch and establish reference again before parking, rather than assuming
the absolute step count equals the physical switch position.

## Approved profile

Use ESP32 profile `n8r2_mission_ptz_hold` and Pi `--ptz-hold-pose`. Operator
has confirmed the mechanical holding capacity and clearance at both Pan ends.
The new PTZ minor 2 contract is explicit in `contracts/ptz_jsonl_v1.md`.

1. On a manually initiated app START, verify fresh stopped vehicle, line and
   PTZ capability. HOME once, set Pan 0, confirmed Z, settle, HOLD.
2. ARM only after the MCU confirms HOLD. Keep the last commanded static
   output through navigation. At each confirmed station STOP, only send
   PTZ_PAN commands (odd 0/180, even 180/0), capture PNGs, HOLD, then re-ARM.
3. At END STOP, HOME to MIN, set neutral Pan at Z=0, PTZ_STOP, then
   complete the mission. The saved images are processed using A00 after END.
4. A PTZ fault aborts the mission. Cancel/STOP after fault does not command
   an unverified lowering motion. Existing vehicle interlock and watchdog apply.

## Offline build

```powershell
pio run -d firmware/esp32s3 -e n8r2_mission_ptz_hold
```

Hardware validation pending. On a stationary support, confirm the new
profile's minor 2 response, PTZ HOME/PRESET/HOLD, no axis motion on ARM,
rejection of PTZ motion while drive is armed, station-only Pan, END HOME,
and revocation on fault or unplug. Keep the separate Phase 8 line test and
physical positioning validation for S01.

After stopping the app supervisor and its current mission, the independent
PTZ test keeps wheels locked and exercises PREPARE, S01, S02 and END:

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
out="$HOME/ptz-hold-dry-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/mission_ptz_dry_run.py --hold-pose \
  --serial-port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00 \
  --camera-device /dev/v4l/by-id/usb-Jieli_Technology_USB_Composite_Device-video-index0 \
  --z 50 --output "$out" 2>&1 | tee "$out.log"
```

Start the Pi service with the new profile only after firmware and bench
verification:

```bash
cd ~/pbl6-vision-phase5
bash scripts/run_vehicle_web_pi.sh
```
