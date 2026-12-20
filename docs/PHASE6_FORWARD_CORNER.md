# Phase 6: forward-only corner continuation

This opt-in `AUTONOMOUS_FIELD --field-forward-corner` mode follows the existing Pure Pursuit command while the line is observed. It confirms a corner from three consecutive current frames using either ground path curvature (absolute value at least 0.8 m^-1), or matching heading and pursuit-command curvature (heading at least 0.55 rad and command curvature at least 1.5 m^-1). The second signal is important when the path curvature fit is unavailable on partial scanlines.

For supported DEGRADED frames after corner confirmation, the existing bounded forward-corner behavior still requires a current forward lookahead, at least two supported normal scanlines, confidence at least 0.60, fresh valid encoders, positive wheel commands, and no suspected marker. It does not reverse a wheel.

## Encoder arc fallback

If and only if a corner was confirmed, Vision becomes LOST with reason `insufficient_scanlines`, and no marker is suspected, the controller can continue a configured forward arc without a current image lookahead. `edge/config/phase6_forward_corner.json` sets the line-center radius to 0.250 m and target turn to pi radians. With 130 mm wheelbase, the geometric inner and outer radii are 0.185 m and 0.315 m. The fallback uses the existing 190 PWM base scaled by those radius ratios, nominally 141/239 PWM for a left turn and 239/141 for a right turn.

Encoder differential estimates yaw: signed `(right_distance - left_distance) / wheelbase`. At pi radians, the fallback sends STOP. It also stops if the total corner exceeds 12 seconds or 0.90 m mean wheel travel, the encoder sample is stale/invalid or counters reset, a marker is suspected, the loss reason differs, camera/Serial faults occur, or the current frame/lease expires. Each command still has a short frame lease and ESP32 watchdog. Completion requires a new manual ARM; it never auto-resumes.

The hand-pushed capture does not establish loaded odometry accuracy or motor speed response. The encoder arc is experimental and must be supervised. Do not interpret this as a Phase PASS or as permission to bypass an emergency stop.

## Run

First run the dry-run command to verify that the logged turn confirmation and encoder arc progress agree with the physical curve. Dry-run connects to Serial for telemetry but never arms or commands motor motion. For FIELD validation, use a clear course, a reachable physical E-stop, and manual ARM only after the vehicle is positioned. `STOP`/`E_STOP` remains available in the Pi console.

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/pbl6-forward-corner-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase6_autonomous.py \
  --mode AUTONOMOUS_DRY_RUN --seconds 120 \
  --serial-port "$port" --camera-height 230mm --normal-path-refit \
  --field-forward-corner --capture-lookahead-loss "$run" \
  2>&1 | tee "$run.log"
```

The dry-run command does not enable motor motion. For a later supervised FIELD run, replace `AUTONOMOUS_DRY_RUN` with `AUTONOMOUS_FIELD`; keep the current firmware and calibration profile. Wait until telemetry is fresh and the app reports LOCKED, then type `ARM PWM FIELD` only when ready.

## Debug fields

- `field_forward_corner.state`: `APPROACH`, `CORNER_CONFIRMING`, `FORWARD_CORNER`, `FORWARD_DEGRADED_CORNER`, or `ENCODER_ARC_FALLBACK`.
- `field_forward_corner.direction`: `1` left, `-1` right.
- `field_forward_corner.corner_distance_m`, `degraded_distance_m`, `degraded_elapsed_s`.
- `fallback_active`, `fallback_progress_deg`, `fallback_target_deg`, `fallback_pwm`.
- Stop events include reason, encoder counts/sample age, applied PWM, and saved pre/post image diagnostics.

Software unit tests do not validate the camera or loaded wheel odometry. Hardware validation is still pending.
