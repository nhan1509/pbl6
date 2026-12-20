#!/usr/bin/env python3
"""Authenticated manual PWM console with camera/encoder session recording.

The browser is only an operator interface. ESP32 remains the final motor
authority; every manual setpoint is signed, bounded, and has a short lease.
"""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import secrets
import sys
from threading import Event, Lock, Semaphore, Thread
from time import monotonic, sleep
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "edge/src"))

from pbl6_edge.communication.native_usb import NativeUsbTransport
from pbl6_edge.communication.serial_service import SerialMode, SerialService, SerialState
from pbl6_edge.camera.usb_profile import load_usb_profile, usb_camera
from pbl6_edge.camera.frames import CameraError

WHEEL_DIAMETER_M = 0.065
WHEELBASE_M = 0.130
PULSES_PER_TURN = 20
MM_PER_PULSE = math.pi * WHEEL_DIAMETER_M * 1000 / PULSES_PER_TURN
CAMERA_FORWARD_M = 0.150
CAMERA_HEIGHT_M = 0.200
REVERSE_MAX = 180
PWM_MAX = 255
LEASE_S = 0.150
COMMAND_STALE_S = 0.300
LOG_LIMIT = 20000
SAMPLE_LIMIT = 1000


def wheel_pwm(direction: str, base: int, differential: int = 0) -> tuple[int, int]:
    """Convert a held direction and speed into signed left/right PWM."""
    if direction not in {"forward", "reverse", "left", "right", "reverse_left", "reverse_right",
                         "spin_left", "spin_right"}:
        raise ValueError("Invalid direction")
    if type(base) is not int or not 1 <= base <= PWM_MAX:
        raise ValueError("Base PWM must be in 1..255")
    if type(differential) is not int or not 0 <= differential <= 120:
        raise ValueError("Steering differential must be in 0..120")
    slow = max(0, base - differential)
    fast = min(PWM_MAX, base + differential)
    values = {
        "forward": (base, base), "reverse": (-min(base, REVERSE_MAX), -min(base, REVERSE_MAX)),
        "left": (slow, fast), "right": (fast, slow),
        "reverse_left": (-min(slow, REVERSE_MAX), -min(fast, REVERSE_MAX)),
        "reverse_right": (-min(fast, REVERSE_MAX), -min(slow, REVERSE_MAX)),
        "spin_left": (-min(base, REVERSE_MAX), min(base, REVERSE_MAX)),
        "spin_right": (min(base, REVERSE_MAX), -min(base, REVERSE_MAX)),
    }[direction]
    if any(v < -REVERSE_MAX or v > PWM_MAX for v in values):
        raise ValueError("PWM exceeds configured bounds")
    return values


class OperatorPermit:
    def __init__(self):
        self.enabled = Event()

    def permits_motion(self):
        return self.enabled.is_set()


class Recorder:
    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=False)
        (directory / "frames").mkdir()
        self._lock = Lock()
        self._rows = 0
        self._samples = 0
        self._stream = (directory / "events.jsonl").open("x", encoding="utf-8", buffering=1)
        self._write({"event": "session_started", "created_utc": datetime.now(timezone.utc).isoformat(),
                     "camera": "USB webcam", "resolution": [320, 240], "target_fps": 30,
                     "camera_height_m": CAMERA_HEIGHT_M, "camera_forward_offset_m": CAMERA_FORWARD_M,
                     "wheel_diameter_m": WHEEL_DIAMETER_M, "wheelbase_m": WHEELBASE_M,
                     "pulses_per_turn": PULSES_PER_TURN,
                     "encoder_note": "Counts are unsigned; direction is taken from commanded signed PWM."})

    def _write(self, row):
        with self._lock:
            if self._rows >= LOG_LIMIT:
                return False
            self._stream.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
            self._stream.flush()
            self._rows += 1
            return True

    def event(self, event, **fields):
        return self._write({"time_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                             "monotonic_s": round(monotonic(), 4), "event": event, **fields})

    def close(self):
        self.event("session_closed")
        self._stream.close()

    def next_sample(self):
        with self._lock:
            if self._samples >= SAMPLE_LIMIT:
                return False
            self._samples += 1
            return True


class ManualConsole:
    def __init__(self, args, token):
        self.args = args
        self.token = token
        self.permit = OperatorPermit()
        self.lock = Lock()
        self.exit = Event()
        self.camera_status = "starting"
        self.camera_model = None
        self.lens_position = None
        self.frame_id = 0
        self.camera_at = 0.0
        self.camera_resolution = (320, 240)
        self.camera_fps = 30
        self.frame = None
        self.jpeg = None
        self.capture_ms = None
        self.camera_thread = None
        self.publisher_thread = None
        self.desired = None
        self.desired_at = 0.0
        self.calibration_kick_pwm = getattr(args, "calibration_kick_pwm", None)
        self.telemetry_at = 0.0
        self.encoder_at = 0.0
        self.last_serial_event = None
        self.firmware = {}
        self.arm_result = None
        self.arm_pending = Event()
        self.arm_reply = Event()
        self.arm_lock = Lock()
        self.last_stop_reason = None
        self.last_record_at = 0.0
        self.service = None
        self.recorder = Recorder(Path(args.output))
        if self.calibration_kick_pwm is not None:
            self.recorder.event("calibration_profile", startup_pwm=self.calibration_kick_pwm, startup_s=.4)
        self.stream_slots = Semaphore(2)

    def log_serial(self, event):
        now = monotonic()
        self.last_serial_event = event
        if event.get("done") == "HELLO":
            self.firmware = {key: event.get(key) for key in ("boot_id", "firmware_profile", "open_loop_profile", "pwm_max", "pwm_field", "manual_pwm_capable")}
        if event.get("serial_state") == "DISCONNECTED":
            self.firmware = {}
            if self.arm_pending.is_set():
                self.arm_result = "SERIAL_DISCONNECTED"
                self.arm_reply.set()
        if event.get("nack") == "ARM_PWM":
            self.arm_result = "MCU_ARM_REJECTED: " + str(event.get("reason"))
            self.arm_reply.set()
        elif event.get("done") == "ARM_PWM":
            self.arm_result = "ARM_CONFIRMED"
            self.arm_reply.set()
        if event.get("reason") and not event.get("nack"):
            self.last_stop_reason = event["reason"]
        if "telemetry" in event:
            self.telemetry_at = now
        if "encoder" in event:
            self.encoder_at = now

    def start(self):
        self.service = SerialService(NativeUsbTransport(self.args.serial_port), self.permit,
                                    SerialMode.PWM_FIELD, logger=self.log_serial,
                                    require_manual_pwm=True, manual_reverse_limit=REVERSE_MAX)
        self.service.start()
        self.camera_thread = Thread(target=self.camera_loop, name="manual-camera", daemon=True)
        self.publisher_thread = Thread(target=self.publisher_loop, name="manual-pwm", daemon=True)
        self.camera_thread.start()
        self.publisher_thread.start()

    def camera_loop(self):
        import cv2
        try:
            profile = load_usb_profile(self.args.usb_profile)
            self.camera_resolution = tuple(profile['resolution'])
            self.camera_fps = profile['fps']
            self.recorder.event("camera_profile", resolution=self.camera_resolution, target_fps=self.camera_fps)
            with usb_camera(profile, self.args.camera_device) as camera:
                self.camera_model = camera.model
                self.lens_position = camera.lens_position
                self.camera_status = "streaming"
                while not self.exit.is_set():
                    started = monotonic()
                    try:
                        captured = camera.capture()
                    except CameraError:
                        self.camera_status = "fault"
                        self.stop("camera_fault")
                        self.exit.wait(.2)
                        continue
                    ok, encoded = cv2.imencode(".jpg", captured.bgr, [cv2.IMWRITE_JPEG_QUALITY, 82])
                    if not ok:
                        raise RuntimeError("JPEG encoding failed")
                    with self.lock:
                        self.frame_id += 1
                        self.camera_at = monotonic()
                        self.frame = captured.bgr.copy()
                        self.jpeg = encoded.tobytes()
                        self.capture_ms = captured.capture_ms
                    self.camera_status = "streaming"
                    self.exit.wait(max(0, 1 / self.camera_fps - (monotonic() - started)))
        except Exception as exc:
            self.camera_status = "fault"
            self.recorder.event("camera_fault", reason=str(exc))
            self.stop("camera_fault")

    def _active_command(self):
        with self.lock:
            if self.desired is None or monotonic() - self.desired_at > COMMAND_STALE_S:
                return None
            return self.desired

    def publisher_loop(self):
        frame_id = 0
        while not self.exit.wait(.05):
            if self.service is None:
                continue
            if self.service.state != SerialState.ARMED:
                if self.permit.enabled.is_set() and not self.arm_pending.is_set():
                    self.permit.enabled.clear()
                    with self.lock:
                        self.desired = None
                    self.recorder.event("manual_arm_lost", serial_state=self.service.state.value)
                continue
            command = self._active_command()
            now = monotonic()
            if self.camera_status != "streaming" or (self.camera_at and now - self.camera_at > .5):
                self.stop("camera_stale")
                continue
            if command is None:
                with self.lock:
                    expired = self.desired is not None and now - self.desired_at > COMMAND_STALE_S
                if expired:
                    self.stop("manual_deadman")
                    continue
                frame_id += 1
                self.service.publish_manual_pwm(frame_id, now, (0, 0), now, valid_until=now + LEASE_S)
                continue
            frame_id += 1
            duty, calibration_phase = self.command_duty(command,now)
            if not self.service.publish_manual_pwm(frame_id, now, duty, now, valid_until=now + LEASE_S):
                continue
            if now - self.last_record_at >= .1:
                self.last_record_at = now
                self.recorder.event("drive_sample", frame_id=frame_id, camera_frame_id=self.frame_id,
                                    direction=command["direction"], base_pwm=command["base_pwm"],
                                    steering_pwm=command["steering_pwm"], target_pwm=duty,
                                    calibration_phase=calibration_phase,
                                    applied_pwm=[self.service.telemetry.get("left_pwm", 0),
                                                 self.service.telemetry.get("right_pwm", 0)],
                                    encoder=self.service.encoder,
                                    telemetry_age_s=round(now - self.telemetry_at, 3) if self.telemetry_at else None,
                                    encoder_age_s=round(now - self.encoder_at, 3) if self.encoder_at else None)

    def arm_blocker(self):
        now = monotonic()
        if self.arm_pending.is_set():
            return "ARM_PENDING"
        if self.service is None or self.service.state == SerialState.DISCONNECTED:
            return "SERIAL_DISCONNECTED"
        if self.service.state == SerialState.HANDSHAKE:
            return "SERIAL_HANDSHAKE_PENDING"
        if self.service.state == SerialState.FAULT or self.service.telemetry.get("fault", "NONE") != "NONE":
            return "FAULT_ACTIVE: " + str(self.service.telemetry.get("fault"))
        if self.service.state == SerialState.ARMED:
            return "ALREADY_ARMED"
        if not self.service.manual_pwm_capable or not self.service.pwm_capable:
            return "FIRMWARE_CAPABILITY_MISSING: n8r2_pwm_field (ol=5, pwm_max=255, manual_pwm=1)"
        if self.camera_status != "streaming":
            return "CAMERA_NOT_STREAMING"
        if not self.telemetry_at or now - self.telemetry_at > .8:
            return "TELEMETRY_STALE"
        if not self.encoder_at or now - self.encoder_at > .8:
            return "ENCODER_STALE"
        if not all(self.service.encoder.get(k) for k in ("left_valid", "right_valid")):
            return "ENCODER_INVALID"
        telemetry = self.service.telemetry
        if telemetry.get("armed") or telemetry.get("left_pwm") != 0 or telemetry.get("right_pwm") != 0:
            return "MOTOR_NOT_STOPPED"
        return None

    def arm(self):
        with self.arm_lock:
            blocker = self.arm_blocker()
            if blocker:
                self.recorder.event("arm_rejected", reason=blocker)
                raise ValueError(blocker)
            self.arm_reply.clear()
            self.arm_result = None
            self.arm_pending.set()
            self.permit.enabled.set()
            try:
                if not self.service.arm("FIELD"):
                    raise ValueError("ARM_LOCAL_REJECTED")
                self.recorder.event("arm_requested", camera_frame_id=self.frame_id)
                if not self.arm_reply.wait(1.0):
                    raise ValueError("ARM_TIMEOUT")
                deadline = monotonic() + .15
                while self.arm_result == "ARM_CONFIRMED" and self.service.state != SerialState.ARMED and monotonic() < deadline:
                    sleep(.005)
                if self.arm_result != "ARM_CONFIRMED" or not self.permit.enabled.is_set():
                    raise ValueError(self.arm_result or "ARM_CANCELLED")
                if self.service.state != SerialState.ARMED:
                    raise ValueError("ARM_TIMEOUT")
                self.recorder.event("arm_confirmed")
                return self.arm_result
            except ValueError as exc:
                self.arm_result = str(exc)
                self.stop("arm_failed")
                self.recorder.event("arm_rejected", reason=str(exc))
                raise
            finally:
                self.arm_pending.clear()

    def stop(self, reason="operator_stop", command="STOP"):
        if self.arm_pending.is_set() and reason != "arm_failed":
            self.arm_result = "ARM_CANCELLED"
            self.arm_reply.set()
        self.permit.enabled.clear()
        with self.lock:
            self.desired = None
        if self.service is not None:
            self.service.stop(reason, command)
        self.recorder.event("operator_stop", reason=reason, command=command)

    def set_drive(self, body):
        if self.service.state != SerialState.ARMED or not self.permit.enabled.is_set():
            raise ValueError("ARM must be active before driving")
        direction = body.get("direction")
        base = body.get("base_pwm")
        steering = body.get("steering_pwm", 0)
        if self.calibration_kick_pwm is not None and (direction != "forward" or steering != 0):
            raise ValueError("Calibration requires forward direction and zero steering")
        duty = wheel_pwm(direction, base, steering)
        now = monotonic()
        with self.lock:
            previous = self.desired
            started = (previous["started_at"] if previous is not None and previous["pwm"] == duty
                       and now-self.desired_at <= COMMAND_STALE_S else now)
            self.desired = {"direction": direction, "base_pwm": base,
                            "steering_pwm": steering, "pwm": duty, "started_at":started}
            self.desired_at = now
        self.recorder.event("drive_command", direction=direction, base_pwm=base,
                            steering_pwm=steering, target_pwm=duty)

    def command_duty(self, command, now):
        if (self.calibration_kick_pwm is not None and now-command["started_at"] < .4
                and command["base_pwm"] < self.calibration_kick_pwm):
            return (self.calibration_kick_pwm,)*2, "startup"
        return command["pwm"], "steady" if self.calibration_kick_pwm is not None else None

    def save_sample(self, label):
        import cv2
        if not isinstance(label, str) or len(label) > 80:
            raise ValueError("Invalid sample label")
        with self.lock:
            image = None if self.frame is None else self.frame.copy()
            camera_frame = self.frame_id
        if image is None:
            raise ValueError("No camera frame available")
        if not self.recorder.next_sample():
            raise ValueError("Session image limit reached")
        name = f"frame-{camera_frame:08d}-{int(monotonic() * 1000)}.png"
        path = self.recorder.directory / "frames" / name
        if not cv2.imwrite(str(path), image):
            raise OSError("Could not save camera image")
        with self.lock:
            command = self.desired
        telemetry = dict(self.service.telemetry) if self.service else {}
        encoder = dict(self.service.encoder) if self.service else {}
        self.recorder.event("sample_saved", label=label, image=f"frames/{name}",
                            camera_frame_id=camera_frame,
                            direction=None if command is None else command["direction"],
                            target_pwm=None if command is None else command["pwm"],
                            applied_pwm=[telemetry.get("left_pwm", 0), telemetry.get("right_pwm", 0)],
                            telemetry=telemetry, encoder=encoder,
                            telemetry_age_s=round(monotonic() - self.telemetry_at, 3) if self.telemetry_at else None,
                            encoder_age_s=round(monotonic() - self.encoder_at, 3) if self.encoder_at else None)
        return {"image": f"frames/{name}", "camera_frame_id": camera_frame}

    def status(self):
        now = monotonic()
        with self.lock:
            desired = self.desired
        telemetry = dict(self.service.telemetry) if self.service else {}
        encoder = dict(self.service.encoder) if self.service else {}
        return {"camera": self.camera_status, "camera_model": self.camera_model,
                "resolution": self.camera_resolution, "target_fps": self.camera_fps, "focus_d": self.lens_position,
                "capture_ms": self.capture_ms, "frame_id": self.frame_id,
                "serial_state": self.service.state.value if self.service else "DISCONNECTED",
                "manual_pwm_capable": bool(self.service and self.service.manual_pwm_capable),
                "hardware_mode": "REAL_HARDWARE",
                "firmware": self.firmware,
                "firmware_version": None,
                "arm_blocker": self.arm_blocker(),
                "arm_result": self.arm_result,
                "control_owner": "MANUAL" if self.service and self.service.state == SerialState.ARMED and self.permit.enabled.is_set() else "LOCKED",
                "last_stop_reason": self.last_stop_reason,
                "last_serial_event": self.last_serial_event,
                "telemetry_age_s": round(now - self.telemetry_at, 3) if self.telemetry_at else None,
                "encoder_age_s": round(now - self.encoder_at, 3) if self.encoder_at else None,
                "telemetry": telemetry, "encoder": encoder,
                "armed_by_operator": self.permit.enabled.is_set(),
                "desired": desired, "reverse_pwm_limit": REVERSE_MAX, "forward_pwm_limit": PWM_MAX,
                "lease_ms": int(LEASE_S * 1000), "deadman_ms": int(COMMAND_STALE_S * 1000)}

    def close(self):
        self.exit.set()
        self.permit.enabled.clear()
        if self.service is not None:
            self.service.stop("server_shutdown")
            sleep(.05)
            self.service.close()
        if self.camera_thread is not None:
            self.camera_thread.join(timeout=6)
        if self.publisher_thread is not None:
            self.publisher_thread.join(timeout=1)
        self.recorder.close()


PAGE = r'''<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>PBL6 · Điều khiển thủ công</title><style>
:root{color-scheme:dark;font:16px system-ui}body{margin:0 auto;max-width:1100px;padding:16px;background:#11151a;color:#f3f6fa}
h1{font-size:1.35rem;margin:4px 0 12px}.grid{display:grid;grid-template-columns:minmax(300px,1.3fr) minmax(280px,1fr);gap:16px}
section{background:#1d252e;border-radius:12px;padding:14px;margin-bottom:12px}#preview{width:100%;display:block;background:#050607;aspect-ratio:4/3;object-fit:contain}
.status{line-height:1.7;white-space:pre-wrap}.controls{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}
button{min-height:58px;border:0;border-radius:10px;background:#315d86;color:white;font-weight:700;font-size:1rem;touch-action:none}
button:active{filter:brightness(1.35)}button.stop{background:#b4232e}button.e{background:#78151b}button.record{background:#26734c}
button[disabled]{opacity:.4}label{display:block;margin:10px 0}input[type=range]{width:100%}.row{display:flex;gap:8px}.row button{flex:1}
input.token{width:100%;box-sizing:border-box;padding:10px;background:#101419;color:white;border:1px solid #65717c;border-radius:8px}
small{color:#bdc9d5}.warn{color:#ffc766}.hidden{display:none}@media(max-width:760px){.grid{grid-template-columns:1fr}body{padding:10px}}
</style><h1>Điều khiển thủ công · USB Webcam + ESP32</h1>
<section><label>Session token (xem trong console Pi)<input id="token" class="token" autocomplete="off"></label>
<div class="row"><button id="arm">ARM FIELD</button><button id="stop" class="stop">STOP / DISARM</button><button id="estop" class="e">E‑STOP</button></div>
<div id="status" class="status">Đang chờ status…</div><small class="warn">Chỉ điều khiển khi xe được kê hoặc khu vực thử đã dọn trống. Nút STOP luôn thu hồi ARM.</small></section>
<div class="grid"><section><img id="preview" alt="USB Webcam"><div class="row"><button id="record" class="record">Lưu ảnh + telemetry</button><button id="clear">CLEAR FAULT</button></div><label>Nhãn mẫu<input id="label" class="token" value="manual-corner"></label><p><small id="recordmsg"></small></p></section>
<section><label>Tốc độ nền PWM: <b id="speedv">190</b><input id="speed" type="range" min="1" max="255" value="190"></label>
<label>Chênh lệch lái PWM: <b id="steerv">30</b><input id="steer" type="range" min="0" max="120" value="30"></label>
<div class="controls"><span></span><button data-dir="forward">▲ Tiến</button><span></span>
<button data-dir="left">◀ Trái</button><button data-dir="forward">● Thẳng</button><button data-dir="right">Phải ▶</button>
<button data-dir="reverse_left">◀ Lùi trái</button><button data-dir="reverse">▼ Lùi</button><button data-dir="reverse_right">Lùi phải ▶</button></div>
<div class="row"><button data-dir="spin_left">⟲ Xoay trái</button><button data-dir="spin_right">Xoay phải ⟳</button></div>
<button id="release" class="stop" style="width:100%">NHẢ NÚT / DỪNG BÁNH</button>
<p><small>Lùi giới hạn ±180 PWM; tiến tối đa 255. Mỗi lệnh có lease 150 ms. Thả nút hoặc mất heartbeat 300 ms sẽ phát PWM 0; STOP khóa phiên.</small></p></section></div>
<script>
const $=s=>document.querySelector(s), token=$('#token'), status=$('#status'); let held=null, timer=null, lastStatus={}, streamToken='', operatorMessage='';
function auth(){return {'Authorization':'Bearer '+token.value.trim(),'Content-Type':'application/json'}}
async function post(path,data={}){const r=await fetch(path,{method:'POST',headers:auth(),body:JSON.stringify(data),cache:'no-store'});const d=await r.json();if(!r.ok)throw Error(d.error||r.statusText);return d}
let drivePending=false, activePointer=null;
async function sendDrive(){
  if(!held||drivePending)return;
  drivePending=true;
  try{await post('/api/drive',{direction:held,base_pwm:+$('#speed').value,steering_pwm:+$('#steer').value})}
  catch(e){operatorMessage='Lệnh bị từ chối: '+e.message;status.textContent=operatorMessage;release()}
  finally{drivePending=false;if(!held)post('/api/release').catch(()=>{})}
}
function release(){held=null;activePointer=null;if(timer){clearInterval(timer);timer=null}post('/api/release').catch(()=>{})}
document.querySelectorAll('[data-dir]').forEach(b=>{
  b.addEventListener('pointerdown',e=>{
    if(activePointer!==null||drivePending||b.disabled)return;
    e.preventDefault();b.setPointerCapture(e.pointerId);activePointer=e.pointerId;
    held=b.dataset.dir;sendDrive();timer=setInterval(sendDrive,80);
  });
  for(const ev of ['pointerup','pointercancel','lostpointercapture'])b.addEventListener(ev,e=>{if(activePointer===e.pointerId)release()});
});
$('#release').onclick=release;$('#speed').oninput=()=>$('#speedv').textContent=$('#speed').value;$('#steer').oninput=()=>$('#steerv').textContent=$('#steer').value;
$('#arm').onclick=async()=>{try{await post('/api/arm');operatorMessage='Đã gửi ARM; chờ ESP32 xác nhận.';status.textContent=operatorMessage}catch(e){operatorMessage='ARM bị từ chối: '+e.message;status.textContent=operatorMessage}};
$('#stop').onclick=async()=>{release();try{await post('/api/stop')}catch(e){status.textContent=e.message}};
$('#estop').onclick=async()=>{release();if(confirm('Kích hoạt E‑STOP và giữ lỗi?'))try{await post('/api/e_stop')}catch(e){status.textContent=e.message}};
$('#clear').onclick=async()=>{try{await post('/api/clear_fault');status.textContent='Đã gửi CLEAR_FAULT.'}catch(e){status.textContent=e.message}};
$('#record').onclick=async()=>{try{const r=await post('/api/record',{label:$('#label').value});$('#recordmsg').textContent='Đã lưu '+r.image+' (frame '+r.camera_frame_id+')'}catch(e){$('#recordmsg').textContent='Lỗi: '+e.message}};
async function refresh(){if(!token.value.trim())return;try{const r=await fetch('/status.json',{headers:auth(),cache:'no-store'});if(!r.ok)throw Error();const s=await r.json();lastStatus=s;document.querySelectorAll('[data-dir]').forEach(b=>b.disabled=s.control_owner!=='MANUAL');$('#arm').disabled=!!s.arm_blocker;status.textContent=`Camera ${s.camera_model||'—'} · ${s.camera} · ${s.resolution.join('×')} · frame ${s.frame_id} · focus ${s.focus_d}\nSerial ${s.serial_state} · manual PWM ${s.manual_pwm_capable?'có':'không'} · ARM ${s.armed_by_operator?'có':'không'}\nPWM thực tế ${s.telemetry.left_pwm??0} / ${s.telemetry.right_pwm??0} · fault ${s.telemetry.fault||'—'} · lease ${s.telemetry.lease_remaining_ms??0} ms\nEncoder ${s.encoder.left_count??'—'} / ${s.encoder.right_count??'—'} · ${s.encoder.left_valid?'valid':'invalid'} / ${s.encoder.right_valid?'valid':'invalid'} · capture ${s.capture_ms??'—'} ms\n${s.hardware_mode} | Owner ${s.control_owner} | Firmware ${s.firmware_version??'unknown'} | Profile ${s.firmware.firmware_profile??'?'}/ol=${s.firmware.open_loop_profile??'?'}\nEncoder age ${s.encoder_age_s??'?'} s | ARM ${s.arm_blocker??s.arm_result??'READY'} | Stop ${s.last_stop_reason??'?'}${operatorMessage?'\n'+operatorMessage:''}`;if(streamToken!==token.value.trim()){$('#preview').src='/stream.mjpg?token='+encodeURIComponent(token.value.trim());streamToken=token.value.trim()}}catch{status.textContent='Chưa kết nối. Kiểm tra token, tunnel và trạng thái Pi.'}}
token.onchange=refresh;setInterval(refresh,1000);window.addEventListener('blur',release);document.addEventListener('visibilitychange',()=>{if(document.hidden)release()});
</script></html>'''


def make_handler(console):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "PBL6Manual/1"

        def log_message(self, *_args):
            return

        def _send(self, code, body, content_type="application/json"):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self):
            supplied = self.headers.get("Authorization", "")
            query_token = dict(part.split("=", 1) for part in urlparse(self.path).query.split("&") if "=" in part).get("token", "")
            if query_token:
                supplied = "Bearer " + query_token
            return secrets.compare_digest(supplied, "Bearer " + console.token)

        def _body_bytes(self):
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 2048:
                self.close_connection = True
                raise ValueError("Request body too large")
            return self.rfile.read(length) or b"{}"

        @staticmethod
        def _decode_body(raw):
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError("JSON object required")
            return value

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/":
                return self._send(200, PAGE, "text/html; charset=utf-8")
            if path == "/favicon.ico":
                self.send_response(204)
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                return
            if path not in ("/status.json", "/stream.mjpg"):
                return self._send(404, json.dumps({"error": "not_found"}))
            if not self._authorized():
                return self._send(401, json.dumps({"error": "unauthorized"}))
            if path == "/status.json":
                return self._send(200, json.dumps(console.status(), allow_nan=False))
            if path == "/stream.mjpg":
                if not console.stream_slots.acquire(blocking=False):
                    return self._send(503, json.dumps({"error": "stream_limit"}))
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    last_frame = -1
                    while not console.exit.is_set():
                        with console.lock:
                            frame_id, jpeg = console.frame_id, console.jpeg
                        if jpeg and frame_id != last_frame:
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                             + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                            last_frame = frame_id
                        sleep(.03)
                except (ConnectionError, TimeoutError, OSError):
                    pass
                finally:
                    console.stream_slots.release()
                return
            self._send(404, json.dumps({"error": "not_found"}))

        def do_POST(self):
            try:
                raw_body = self._body_bytes()
            except (ValueError, OSError) as exc:
                return self._send(400, json.dumps({"error": str(exc)}))
            if not self._authorized():
                return self._send(401, json.dumps({"error": "unauthorized"}))
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlparse(origin)
                if parsed.netloc != self.headers.get("Host"):
                    return self._send(403, json.dumps({"error": "origin_rejected"}))
            try:
                path = urlparse(self.path).path
                body = self._decode_body(raw_body)
                if path == "/api/arm":
                    result = {"ok": True, "arm_result": console.arm()}
                elif path == "/api/drive":
                    console.set_drive(body); result = {"ok": True}
                elif path == "/api/release":
                    with console.lock:
                        console.desired = None
                    result = {"ok": True}
                elif path == "/api/stop":
                    console.stop(); result = {"ok": True}
                elif path == "/api/e_stop":
                    console.stop("operator_e_stop", "E_STOP"); result = {"ok": True}
                elif path == "/api/clear_fault":
                    if not console.service.clear_fault(): raise ValueError("CLEAR_FAULT not available")
                    result = {"ok": True}
                elif path == "/api/record":
                    result = console.save_sample(body.get("label", "operator"))
                else:
                    return self._send(404, json.dumps({"error": "not_found"}))
                self._send(200, json.dumps(result))
            except (ValueError, OSError, RuntimeError) as exc:
                self._send(400, json.dumps({"error": str(exc)}))

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8082)
    parser.add_argument("--serial-port", required=True)
    parser.add_argument("--output", default=None)
    parser.add_argument("--usb-profile", type=Path, default=ROOT / "edge/config/usb_webcam.json")
    parser.add_argument("--camera-device")
    parser.add_argument("--allow-lan", action="store_true", help="allow binding beyond loopback; use bearer token")
    parser.add_argument("--calibration-kick-pwm",type=int,help="Forward-only measurement: startup duty for 400 ms while held")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be 1..65535")
    if args.calibration_kick_pwm is not None and not 1 <= args.calibration_kick_pwm <= PWM_MAX:
        parser.error("Calibration startup PWM must be 1..255")
    if args.host not in ("127.0.0.1", "::1", "localhost") and not args.allow_lan:
        parser.error("Non-loopback bind requires explicit --allow-lan")
    if args.output is None:
        args.output = str(ROOT / "data/manual-drive" / datetime.now().strftime("%Y%m%d-%H%M%S"))
    token = secrets.token_urlsafe(24)
    console = ManualConsole(args, token)
    print("----------------------------------------\nPBL6 MANUAL DRIVE\n----------------------------------------", flush=True)
    print(json.dumps({"event": "manual_server_starting", "host": args.host, "port": args.port,
                      "output": args.output, "reverse_pwm_limit": REVERSE_MAX,
                      "forward_pwm_limit": PWM_MAX, "lease_ms": int(LEASE_S * 1000),
                      "deadman_ms": int(COMMAND_STALE_S * 1000)}, separators=(",", ":")), flush=True)
    try:
        with open("/dev/tty", "w", encoding="utf-8") as tty:
            print("PBL6 manual UI bearer token (shown on terminal only; not written to session log): " + token,
                  file=tty, flush=True)
    except OSError as exc:
        raise RuntimeError("An interactive terminal is required to display the one-time UI token safely") from exc
    console.start()
    server = None
    try:
        server = ThreadingHTTPServer((args.host, args.port), make_handler(console))
        server.daemon_threads = True
        print(json.dumps({"event": "manual_server_ready", "url": f"http://{args.host}:{args.port}/"}), flush=True)
        server.serve_forever(poll_interval=.2)
    except KeyboardInterrupt:
        pass
    finally:
        console.stop("server_shutdown")
        if server is not None:
            server.shutdown()
            server.server_close()
        console.close()
        print("----------------------------------------", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
