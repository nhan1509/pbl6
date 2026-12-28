"""Phase 8 operator-started mission using existing USB vision and Serial V1."""
import argparse
from contextlib import ExitStack
from collections import deque
from datetime import datetime
import json
from math import pi, isfinite
from pathlib import Path
from queue import Empty, Full, Queue
import secrets
import subprocess
import sys
from threading import Event, Lock, Thread
from time import monotonic, process_time, sleep

import cv2

from phase6_autonomous import ROOT, OperatorPermit, encoder_speed
from autonomous_web import AutonomousPreview, PAGE
from camera_debug import serve
from route_page import ROUTES
from inspect_page import INSPECT
from lookahead_record import LookaheadRecorder
from pbl6_edge.camera.frames import CameraError
from pbl6_edge.camera.experimental_reader import ExperimentalCameraReader
from pbl6_edge.camera.usb_profile import load_usb_profile, usb_camera, usb_tracking
from pbl6_edge.communication.native_usb import NativeUsbTransport
from pbl6_edge.communication.serial_service import SerialMode, SerialService, SerialState
from pbl6_edge.control.experimental_corner import ExperimentalCornerController, load_config, load_wheel_map
from pbl6_edge.control.spin_turn import HalfTurn
from pbl6_edge.control.active_recovery import ActiveRecovery, RecoveryConfig
from pbl6_edge.mission.manager import (MissionManager, MockStationTaskExecutor, Snapshot, State,
                                       MOVING, TERMINAL, entered_motion_state, fresh_motion_frame)
from pbl6_edge.mission.encoder_guard import EncoderGuard
from pbl6_edge.mission.route_store import RouteStore, StationAnalyzer
from pbl6_edge.vision.marker_validation import LiveMarkerMonitor, load_marker_config, observe_bars
from pbl6_edge.vision.pipeline import VisionPipeline
from pbl6_edge.vision.turn_line import find_direction
from pbl6_edge.vision.models import TrackingState


class MotorPort:
    def __init__(self, service, permit, dry):
        self.service, self.permit, self.dry = service, permit, dry
        self.virtual_armed = False
        self.arm_at = self.stop_at = None
        self.operator_inhibit = Event()

    def blocked(self):
        return self.operator_inhibit.is_set()

    def enable(self, now, hold_s=.18):
        if not self.dry and not self.blocked():
            self.permit.fresh_until = now+hold_s
            self.permit.enabled.set()

    def disable(self):
        self.permit.enabled.clear()

    def arm(self):
        if self.blocked():
            return False
        if self.dry:
            self.virtual_armed, self.arm_at = True, monotonic()
            return True
        return self.service.arm('FIELD')

    def stop(self, reason, emergency=False):
        if self.dry:
            self.virtual_armed, self.stop_at = False, monotonic()
        else:
            self.service.stop(reason, 'E_STOP' if emergency else 'STOP')

    def publish(self, frame_id, timestamp, duty, now, deadline):
        if self.blocked():
            return False
        return self.dry or self.service.publish_pwm(frame_id,timestamp,duty,now,valid_until=deadline)

    @property
    def turn_ready(self):
        return not self.dry and self.service.turn_capable

    def publish_turn(self, frame_id, timestamp, duty, now):
        if self.blocked():
            return False
        lease = TURN_ADVANCE_LEASE_S if min(duty) > 0 else TURN_LEASE_S
        return self.service.publish_turn_pwm(frame_id,timestamp,duty,now,valid_until=now+lease)

    @property
    def last_rejection(self):
        return self.service.last_motion_rejection


def read_last_stop(path):
    if path is None:
        return None
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def write_last_stop(path, record):
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


# At 24 frames/s one slow frame can age 180 ms. The ESP32 lease still stops the
# motors on its own if commands cease.
MOTION_AGE_S = .28
MOTION_LEASE_MS = 300
TURN_LEASE_S = .28
TURN_ADVANCE_LEASE_S = .19
TURN_STATES = (State.TURNING, State.TURN_STOPPING)
START_STATIC_FRAMES = 20
# The camera delivers a frame about every 42 ms, and the reader waits 50 ms. One
# late frame is normal; keep the last command for at most this long.
CAMERA_MISS_FRAMES = 3
CAMERA_MISS_S = .20
SLOW_LOOP_S = .15
START_BAR_CHECK_S = .2


def bars_ahead(marker):
    """Positions of bars seen in at least two pictures, meters ahead of the axle."""
    if marker.get('distance_m') is None:
        return []
    return [center-marker['distance_m'] for center, frames in
            zip(marker.get('pending_bar_centers_m',()),marker.get('pending_bar_support_frames',())) if frames >= 2]


def stop_heading(navigator):
    """Left-positive angle from the car to the line it followed, from the last sight and odometry."""
    remembered = navigator.remembered_line(True)
    return None if remembered is None else remembered[2]


class LogWriter:
    """Write log lines from a worker, so a slow SD card or terminal cannot hold the control loop."""
    def __init__(self, write):
        self.write, self.queue = write, Queue()
        self.closed = False
        self.thread = Thread(target=self.run,name='mission-log',daemon=True)
        self.thread.start()

    def run(self):
        while True:
            line = self.queue.get()
            if line is None:
                return
            try:
                self.write(line)
            except (OSError,ValueError):
                pass

    def put(self, line):
        if self.closed:
            self.write(line)
        else:
            self.queue.put(line)

    def close(self):
        if not self.closed:
            self.closed = True
            self.queue.put(None)
            self.thread.join(5.)


class LoopTimer:
    """Name the stage that made one control cycle slow."""
    def __init__(self):
        self.start, self.cpu, self.marks = monotonic(), process_time(), []

    def mark(self, stage):
        self.marks.append((stage,monotonic()))

    def slow(self):
        now = monotonic()
        if now-self.start < SLOW_LOOP_S:
            return None
        stages, previous = {}, self.start
        for stage, at in self.marks:
            stages[stage] = round((at-previous)*1000)
            previous = at
        stages['rest'] = round((now-previous)*1000)
        # Low CPU time means the process waited; high CPU time means it computed.
        return dict(total_ms=round((now-self.start)*1000),cpu_ms=round((process_time()-self.cpu)*1000),stages_ms=stages)


class StartBarGate:
    """Tell the operator before departure that START is outside the camera view."""
    def __init__(self, required, observe):
        self.required, self.observe = required, observe
        self.seen, self.next_check = deque(maxlen=5), 0.

    def update(self, now, image):
        if self.required and image is not None and now >= self.next_check:
            self.next_check = now+START_BAR_CHECK_S
            self.seen.append(len(self.observe(image).bars))

    def blocker(self):
        if not self.required:
            return None
        if len(self.seen) < 3:
            return 'Đang tìm vạch START trong ảnh camera dò line.'
        if sum(bars == 1 for bars in self.seen) >= 3:
            return None
        if sum(bars > 1 for bars in self.seen) >= 3:
            return 'Camera thấy nhiều vạch ngang. Đặt xe tại vạch START, không đặt tại trạm.'
        return 'Camera chưa thấy vạch START. Lùi xe khoảng 2 cm, giữ line ở giữa ảnh.'


class PowerMonitor:
    """Report Raspberry Pi under-voltage, which resets USB devices and slows the loop."""
    def __init__(self, emit, interval_s=3.):
        self.emit, self.interval_s = emit, interval_s
        self.flags, self.closed = None, Event()
        self.thread = Thread(target=self.run,daemon=True)

    @property
    def low(self):
        return bool(self.flags and self.flags & 1)

    def read(self):
        out = subprocess.run(['vcgencmd','get_throttled'],capture_output=True,text=True,timeout=2,check=True).stdout
        return int(out.strip().split('=')[1],16)

    def run(self):
        while not self.closed.is_set():
            try:
                flags = self.read()
            except (OSError,ValueError,IndexError,subprocess.SubprocessError):
                return
            if flags != self.flags:
                self.flags = flags
                self.emit(dict(event='pi_power',throttled=hex(flags),under_voltage_now=bool(flags & 1),
                               throttled_now=bool(flags & 4)))
            self.closed.wait(self.interval_s)

    def close(self):
        self.closed.set()
        if self.thread.ident is not None:
            self.thread.join(3.)


def mission_page():
    controls = '''<section id="controls">
<style>
#controls { background:#202830; padding:1rem; border-radius:.7rem; margin:1rem 0; }
#controls label { display:inline-grid; gap:.3rem; margin:.4rem .8rem .4rem 0; }
#controls input { padding:.6rem; border:1px solid #52606d; border-radius:.35rem; background:#14191e; color:#edf1f5; }
#controls button { padding:.65rem .9rem; margin:.25rem; border:0; border-radius:.4rem; cursor:pointer; background:#3478c9; color:white; }
#controls button:disabled { opacity:.45; cursor:not-allowed; }
#controls .danger { background:#bd3434; font-weight:700; }
#readiness { font-weight:600; }
</style>
<h2>Điều khiển chuyến</h2>
<p>Xe tự nhận cụm START, trạm và END theo tuyến; Z là độ cao quét tại trạm.</p>
<label>Mã phiên <input id="mission-token" type="password" autocomplete="off"></label>
<label>Z quét (mm) <input id="scan-z" type="number" min="0" max="150" step="1" value="130"></label>
<p id="readiness" role="status">Đang đọc trạng thái interlock…</p>
<button id="start" onclick="mission('START')" disabled>Bắt đầu chuyến</button>
<button onclick="mission('PAUSE')">Tạm dừng</button>
<button onclick="mission('RESUME')">Tiếp tục</button>
<button onclick="mission('ABORT')">Dừng chuyến</button>
<button class="danger" onclick="mission('E_STOP')">DỪNG KHẨN</button>
<button id="reset-ptz" onclick="resetPtz()" disabled>Khôi phục PTZ</button>
<button id="turn" onclick="turnAround()" disabled>Quay đầu 180°</button>
<p id="ptz-reset-readiness" role="status">Đang kiểm tra điều kiện khôi phục PTZ…</p>
<p id="turn-readiness" role="status">Đang kiểm tra điều kiện quay đầu…</p>
<p id="mission-reply" role="status"></p></section>
<script>
const token=()=>document.getElementById('mission-token').value;
async function mission(command){
  if(command==='E_STOP'&&!confirm('Gửi lệnh dừng khẩn đến xe?'))return;
  const body={command};
  if(command==='START'||command==='TURN')body.z=Number(document.getElementById('scan-z').value);
  if(command==='RESET_PTZ')body.confirmed=true;
  try{const r=await fetch('/mission/command',{method:'POST',headers:{'Content-Type':'application/json','X-Mission-Token':token()},body:JSON.stringify(body)});
    const data=await r.json();document.getElementById('mission-reply').textContent=data.message|| (r.ok?'Đã nhận lệnh.':'Lệnh bị từ chối.');
  }catch(e){document.getElementById('mission-reply').textContent='Mất kết nối với bộ điều khiển Pi.';}
}
async function turnAround(){if(confirm('Đặt trục bánh ngay trên vạch. Xe sẽ tiến khoảng 10 cm rồi quay trái 180°. Phía trước và quanh xe đã trống 30 cm chưa?'))await mission('TURN');}
async function resetPtz(){if(confirm('Chỉ tiếp tục nếu vùng chuyển động PTZ đã thông thoáng. Gửi yêu cầu khôi phục PTZ?'))await mission('RESET_PTZ');}
</script>'''
    page = PAGE.decode().replace('<details>\n<summary>', controls+INSPECT+ROUTES+'<details>\n<summary>')
    page = page.replace('<title>PBL6 · Điều khiển và giám sát xe</title>', '<title>PBL6 · Điều khiển xe</title>')
    return page.encode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('AUTONOMOUS_DRY_RUN','AUTONOMOUS_FIELD'), required=True)
    parser.add_argument('--usb-profile',type=Path,default=ROOT/'edge/config/usb_webcam_measured_130mm.json')
    parser.add_argument('--experimental-wheel-map',type=Path,required=True)
    parser.add_argument('--serial-port',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--task-seconds',type=float)
    parser.add_argument('--ptz-camera-device',help='Separate plant-inspection USB webcam; enables Phase 9 station tasks')
    parser.add_argument('--ptz-hold-pose',action='store_true',help='Require PTZ protocol minor 2 and keep the confirmed pose during navigation')
    parser.add_argument('--allow-ptz-encoder-drift',action='store_true',help='Ignore changes in counts after PTZ enters a verified stop')
    parser.add_argument('--allow-missing-start',action='store_true',help='Bench/partial-route test: accept a station before START is observed')
    parser.add_argument('--mock-healthy',action='store_true',help='Label completed-mission images as simulated healthy leaves')
    parser.add_argument('--leaf-model',type=Path,default=ROOT/'edge/models/A00_int8_640ct.onnx')
    parser.add_argument('--leaf-confidence',type=float,default=.25)
    parser.add_argument('--routes-dir',type=Path,default=Path.home()/'pbl6-routes',help='Saved inspection routes shown on the web page')
    parser.add_argument('--capture-settle',type=float,default=2.5,help='Seconds of camera streaming after Pan stops and before a photo')
    parser.add_argument('--web-port',type=int,default=8081)
    parser.add_argument('--web-host',default='127.0.0.1',help='Bind web control UI to this address')
    parser.add_argument('--web-token-file',type=Path,help='Protected stable command token shared across supervisor restarts')
    parser.add_argument('--last-stop-file',type=Path,
                        default=Path.home()/'.config/pbl6-web/last_stop.json',
                        help='Protected path for the latest vehicle stop summary')
    parser.add_argument('--no-web',action='store_true')
    args = parser.parse_args(argv)
    dry = args.mode == 'AUTONOMOUS_DRY_RUN'
    if not 0 <= args.capture_settle <= 5:
        parser.error('--capture-settle must be 0..5 seconds')
    cfg, segments = load_config(ROOT/'edge/config/experimental_corner.json','mission')
    mission_cfg = json.loads((ROOT/'edge/config/phase8_mission.json').read_text(encoding='utf-8'))
    zero_valid_keys = ('curve_entry_advance_m','curve_entry_advance_left_m','curve_entry_advance_right_m',
                       'curve_entry_yaw_deadband_pulses','curve_s02_exit_overshoot_pulses',
                       'curve_left_exit_yaw_trim_deg','curve_right_exit_yaw_trim_deg','curve_left_search_max_deg','curve_right_search_max_deg','marker_allow_secondary_single_frame','turn_at_end','turn_advance_m','start_turn_advance_m','return_to_start')
    if (mission_cfg.get('version') != 1 or any(type(v) not in (int,float) or not isfinite(v) or v < 0
            or (v == 0 and key not in zero_valid_keys) for key,v in mission_cfg.items())
            or mission_cfg['stop_stable_s'] < .5 or mission_cfg['stop_timeout_s'] <= mission_cfg['stop_stable_s']
            or not .02 <= mission_cfg['marker_dedup_m'] < .065 or mission_cfg['marker_clearance_m'] < .03
            or mission_cfg['curve_radius_m'] != .25 or not 2 <= mission_cfg['curve_min_curvature_per_m'] < mission_cfg['curve_max_curvature_per_m'] <= 8
            or not .15 <= mission_cfg['curve_min_heading_rad'] <= .5 or type(mission_cfg['curve_confirm_frames']) is not int
            or not 2 <= mission_cfg['curve_confirm_frames'] <= 5
            or not 18 <= mission_cfg['curve_s02_start_pulses'] <= 22
            or not 26 <= mission_cfg['curve_s02_entry_pulses'] <= 30
            or not 1.7 <= mission_cfg['curve_s02_min_steering_per_m'] <= 3.
            or type(mission_cfg.get('curve_s02_exit_overshoot_pulses',0)) is not int
            or mission_cfg.get('curve_s02_exit_overshoot_pulses',0) not in (0,1)
            or type(mission_cfg.get('curve_s04_start_pulses')) is not int
            or type(mission_cfg.get('curve_s04_entry_pulses')) is not int
            or not 19 <= mission_cfg['curve_s04_start_pulses'] <= 21
            or not 25 <= mission_cfg['curve_s04_entry_pulses'] <= 27
            or not 0 <= mission_cfg.get('curve_entry_advance_m',0) <= .10
            or not 0 <= mission_cfg.get('curve_entry_advance_left_m',0) <= .10
            or not 0 <= mission_cfg.get('curve_entry_advance_right_m',0) <= .10
            or not .5 <= mission_cfg.get('curve_entry_timeout_s',0) <= 2.
            or type(mission_cfg.get('curve_entry_yaw_deadband_pulses')) is not int
            or not 0 <= mission_cfg['curve_entry_yaw_deadband_pulses'] <= 1
            or not .01 <= mission_cfg.get('curve_entry_slow_remaining_m',0) <= .03
            or not 0 <= mission_cfg.get('curve_left_exit_yaw_trim_deg',0) <= 25
            or not 0 <= mission_cfg.get('curve_right_exit_yaw_trim_deg',0) <= 25
            or not 0 <= mission_cfg.get('curve_left_search_max_deg',0) <= 60
            or not 0 <= mission_cfg.get('curve_right_search_max_deg',0) <= 60
            or not .13 <= mission_cfg.get('curve_left_effective_wheelbase_m',.143) <= .18
            or not .13 <= mission_cfg.get('curve_right_effective_wheelbase_m',.156) <= .18
            or not .70 <= mission_cfg.get('marker_scan_arc_exit_fraction',0) <= .95
            or not .05 <= mission_cfg.get('marker_final_approach_mps',0) <= .08
            or not .20 <= mission_cfg.get('marker_passage_max_m',0) <= .35
            or not 3 <= mission_cfg.get('marker_passage_max_s',0) <= 10
            or mission_cfg.get('marker_allow_secondary_single_frame') not in (0,1)
            or mission_cfg.get('turn_at_end',0) not in (0,1)
            or not 0 <= mission_cfg.get('turn_advance_m',0) <= .18
            or not 0 <= mission_cfg.get('start_turn_advance_m',0) <= .18
            or mission_cfg.get('return_to_start',0) not in (0,1)
            or not .15 <= mission_cfg.get('return_start_gap_m',.28) <= .40
            or not .13 <= mission_cfg.get('turn_effective_wheelbase_m',.155) <= .20
            or not .025 <= mission_cfg.get('station_stop_acceptance_m',0) <= .08):
        raise ValueError('Invalid mission configuration')
    cfg.update({key:value for key,value in mission_cfg.items() if key.startswith(('curve_','marker_passage_'))})
    curves = load_wheel_map(args.experimental_wheel_map)
    marker_cfg = load_marker_config(ROOT/'edge/config/marker_validation.json')
    profile = load_usb_profile(args.usb_profile)
    if not profile['calibration_verified'] or not profile.get('device'):
        raise ValueError('Mission requires measured device-specific calibration')
    if args.ptz_camera_device and (dry or args.task_seconds is not None):
        raise ValueError('PTZ station tasks require FIELD and cannot use mock task duration')
    if args.ptz_hold_pose and not args.ptz_camera_device:
        raise ValueError('Held PTZ pose requires an inspection camera')
    if args.ptz_camera_device and (Path(args.ptz_camera_device).resolve() == Path(profile['device']).resolve()
                                   or not Path(args.ptz_camera_device).exists()):
        raise ValueError('Select the separate inspection USB camera device')
    settings, calibration, tracker = usb_tracking(profile,ROOT/'edge/config/phase3_path_tracking.json')
    args.output.mkdir(parents=True,exist_ok=False)
    permit, commands, lock = OperatorPermit(), Queue(maxsize=16), Lock()
    command_feedback = {'message':'Chưa có lệnh điều khiển.'}
    routes, analyzer = RouteStore(args.routes_dir), None
    serial_history = deque(maxlen=24)
    log_lock = Lock()
    # STOP requests use a separate latch and cannot be lost behind ordinary web commands.
    emergency = []
    samples = dict(encoder=None,telemetry=None,stop=None,arm=None,fault=None,hello=False)
    token = secrets.token_urlsafe(24)
    if args.web_token_file:
        token = args.web_token_file.read_text(encoding='utf-8').strip()
        if len(token) < 32 or not token.isascii():
            raise ValueError('Web command token file is invalid')
    with ExitStack() as stack:
        log = stack.enter_context((args.output/'mission.jsonl').open('x',encoding='utf-8',buffering=1))
        def write_line(line):
            log.write(line+'\n')
            print(line,flush=True)

        writer = LogWriter(write_line)
        stack.callback(writer.close)

        def emit(entry):
            row = dict(time=datetime.now().astimezone().isoformat(),**entry)
            line = json.dumps(row,allow_nan=False)
            with log_lock:
                writer.put(line)

        encoder_guard = EncoderGuard()
        phantom = [0,0]

        def receive(event):
            now = monotonic()
            with lock:
                if event.get('reason') or event.get('nack') or event.get('done') in ('ARM_PWM','STOP','E_STOP'):
                    serial_history.append(dict(monotonic_s=now,**event))
                if 'telemetry' in event:
                    samples['telemetry'] = (now,event['telemetry'])
                    encoder_guard.power(now,event['telemetry'].get('left_pwm'),event['telemetry'].get('right_pwm'))
                if 'encoder' in event:
                    sample = dict(event['encoder'])
                    corrected, removed = encoder_guard.update(now,(sample.get('left_count'),sample.get('right_count')))
                    sample.update(left_count=corrected[0],right_count=corrected[1])
                    for i,key in enumerate(('left_valid','right_valid')):
                        if removed[i]:
                            sample[key] = False
                            phantom[i] += removed[i]
                    samples['encoder'] = (now,sample)
                if event.get('done') == 'HELLO':
                    samples['hello'] = True
                if event.get('done') in ('STOP','E_STOP'):
                    samples['stop'] = now
                if event.get('done') == 'ARM_PWM':
                    samples['arm'] = now
                if event.get('nack') or event.get('serial_state') == 'FAULT' or (samples['hello'] and event.get('serial_state') == 'DISCONNECTED'):
                    fault = event.get('telemetry',{}).get('fault')
                    samples['fault'] = event.get('reason') or (fault if fault and fault != 'NONE' else 'serial_fault')
                if event.get('reason') and event.get('serial_state') in ('ARMED','LOCKED') and event['reason'] not in ('marker_stop','turn_stop','operator_pause','operator_reset'):
                    samples['fault'] = event['reason']

        ptz_task = None
        ptz_channel = plant = None
        if args.ptz_camera_device:
            from pbl6_edge.ptz.live_view import PlantLiveView
            from pbl6_edge.ptz.jsonl import PTZChannel
            from pbl6_edge.ptz.station_task import StationPTZTask
            from pbl6_edge.ptz.station_capture import StationCapture, load_station_presets
            presets = load_station_presets(ROOT/'edge/config/phase9_station_ptz.json')
            ptz_channel = PTZChannel()
            capture = StationCapture(args.ptz_camera_device,args.output/'station-images',settle_s=args.capture_settle,retry_s=8.)
            ptz_task = StationPTZTask(ptz_channel,capture,emit,presets,hold_pose=args.ptz_hold_pose)
            def load_detector():
                from pbl6_edge.vision.leaf_disease import LeafDiseaseDetector
                return LeafDiseaseDetector(args.leaf_model,args.leaf_confidence)
            analyzer = StationAnalyzer(routes,load_detector,emit,simulated=args.mock_healthy)
            stack.callback(analyzer.close)
            capture.on_capture = analyzer
            plant = PlantLiveView(capture,emit)
            stack.callback(plant.stop)
            stack.callback(ptz_task.close)
        service = SerialService(NativeUsbTransport(args.serial_port),permit,
                                SerialMode.SERIAL_CONNECTED_SAFE if dry else SerialMode.PWM_FIELD,
                                logger=receive, mission_field=not dry,ptz_channel=ptz_channel,
                                ptz_permit=(lambda: ptz_task.permit) if ptz_task else None)
        service.motion_age_s, service.lease_ms = MOTION_AGE_S, MOTION_LEASE_MS
        motor = MotorPort(service,permit,dry)
        manager = MissionManager(motor,ptz_task or MockStationTaskExecutor(mission_cfg['task_duration_s'] if args.task_seconds is None else args.task_seconds),emit,
                                 meters_per_pulse=pi*cfg['wheel_diameter_m']/cfg['pulses_per_turn'],
                                 stop_stable_s=mission_cfg['stop_stable_s'],stop_timeout_s=mission_cfg['stop_timeout_s'],
                                 arm_timeout_s=mission_cfg['arm_timeout_s'],clearance_m=mission_cfg['marker_clearance_m'],dedup_m=mission_cfg['marker_dedup_m'],
                                 stop_tolerance_m=marker_cfg['stop_tolerance_m'],
                                 stop_acceptance_m=mission_cfg['station_stop_acceptance_m'],
                                 allow_ptz_encoder_drift=args.allow_ptz_encoder_drift,
                                 require_start_marker=not args.allow_missing_start,
                                 half_turn=HalfTurn(pi*cfg['wheel_diameter_m']/cfg['pulses_per_turn'],
                                                    effective_wheelbase_m=mission_cfg.get('turn_effective_wheelbase_m',.155)),
                                 turn_at_end=bool(mission_cfg.get('turn_at_end',0)),
                                 turn_advance_m=mission_cfg.get('turn_advance_m',0.),
                                 start_turn_advance_m=mission_cfg.get('start_turn_advance_m'),
                                 return_to_start=bool(mission_cfg.get('return_to_start',0)),
                                 start_gap_m=mission_cfg.get('return_start_gap_m',.28))
        last_stop = read_last_stop(args.last_stop_file)
        last_stop_saved_key = None
        marker_cfg = {**marker_cfg, 'camera_forward_m': calibration.forward_mount_mm / 1000,
                      'marker_close_width_px': profile.get('marker_close_width_px', 5),
                      'perspective_per_px': profile.get('perspective_per_px', 0.)}
        monitor = LiveMarkerMonitor(marker_cfg,profile['meters_per_pixel_x'],profile['meters_per_pixel_y'],manager.mpp,
                                    allow_secondary_single_frame=bool(mission_cfg['marker_allow_secondary_single_frame']))
        marker_guard = ActiveRecovery(RecoveryConfig.load(ROOT/'edge/config/phase6_recovery.json'))
        navigator = ExperimentalCornerController(cfg,segments,curves,dry_run=dry,dynamic=True)
        pipeline = VisionPipeline(settings,calibration,orientation_width=True)
        recorder = stack.enter_context(LookaheadRecorder(args.output/'diagnostics',tracker,emit,
                                                          capture_field_stops=True,only_field_stops=True))
        reader = ExperimentalCameraReader(usb_camera(profile))
        stack.callback(reader.close)
        service.start()
        stack.callback(service.close)
        stack.callback(motor.disable)
        def enqueue(command, payload=None):
            if command not in ('START','TURN','GOTO','GO_HOME','PTZ_POSE','PAUSE','RESUME','ABORT','E_STOP','RESET_PTZ','SET_PTZ'):
                return False
            if command in ('E_STOP','ABORT','PAUSE'):
                with lock:
                    motor.operator_inhibit.set()
                    if command not in emergency:
                        emergency.append(command)
                return True
            try:
                commands.put_nowait((command, payload or {}))
            except Full:
                return False
            return True

        def web_command(key, body):
            if not secrets.compare_digest(key,token):
                return 401,{'error':'Unauthorized','message':'Mã phiên không đúng hoặc đã hết. Nhập mã phiên hiện tại của Pi.'}
            if not isinstance(body,dict):
                return 400,{'queued':False,'message':'Lệnh không hợp lệ.'}
            command=body.get('command')
            payload={}
            if command=='DELETE_ROUTE':
                refusal=routes.delete(body.get('route'))
                return (409 if refusal else 200),{'queued':False,'message':refusal or 'Đã xóa tuyến.'}
            status=preview.status() if preview else {}
            if command=='GOTO' and status.get('mission_state')=='INSPECTING':
                if body.get('station') not in (status.get('inspection') or {}).get('next',[]):
                    return 409,{'queued':False,'message':'Chỉ chọn được trạm phía trước. Muốn xem trạm đã qua, cho xe về START trước.'}
                payload={'station':body['station']}
            elif command in ('PTZ_POSE','GO_HOME'):
                if status.get('mission_state')!='INSPECTING':
                    return 409,{'queued':False,'message':'Chỉ dùng được khi xe đang dừng kiểm tra tại một trạm.'}
                if command=='PTZ_POSE':
                    pan,z=body.get('pan'),body.get('z')
                    if type(pan) is not int or type(z) is not int or not 0<=pan<=180 or not 0<=z<=150:
                        return 400,{'queued':False,'message':'Pan từ 0 đến 180 độ, Z từ 0 đến 150 mm.'}
                    payload={'pan':pan,'z':z}
            elif command in ('START','TURN','GOTO'):
                z=body.get('z')
                if type(z) is not int or not 0<=z<=150:
                    return 400,{'queued':False,'message':'Z phải là số nguyên từ 0 đến 150 mm.'}
                if command=='GOTO' and (type(body.get('station')) is not int or not 1<=body['station']<=6):
                    return 400,{'queued':False,'message':'Chọn trạm từ 1 đến 6.'}
                blocker=status.get('turn_blocker' if command=='TURN' else 'start_blocker') if preview else 'Web chưa sẵn sàng.'
                if blocker or status.get('mission_state')!='IDLE':
                    return 409,{'queued':False,'message':blocker or 'Xe đang bận.'}
                payload={'z':z,'station':body.get('station')}
            elif command=='RESET_PTZ':
                if body.get('confirmed') is not True:
                    return 400,{'queued':False,'message':'Cần xác nhận khôi phục PTZ.'}
                blocker=preview.status().get('ptz_reset_blocker') if preview else 'Web chưa sẵn sàng.'
                if blocker:
                    return 409,{'queued':False,'message':blocker}
            elif command not in ('PAUSE','RESUME','ABORT','E_STOP'):
                return 400,{'queued':False,'message':'Lệnh không được hỗ trợ.'}
            ok=enqueue(command,payload)
            return (202 if ok else 409),{'queued':ok,'message':'Đã nhận lệnh.' if ok else 'Hàng đợi lệnh đang bận.'}

        def web_get(path):
            if path == '/plant.jpg':
                picture = plant.latest() if plant else None
                return None if picture is None else ('image/jpeg',picture)
            return routes.web_get(path)

        def console():
            for line in sys.stdin:
                enqueue(line.strip().upper())
            enqueue('ABORT')

        Thread(target=console,daemon=True).start()
        preview = None
        if not args.no_web:
            preview = stack.enter_context(AutonomousPreview(tracker,args.mode))
            stack.enter_context(serve(args.web_host,args.web_port,preview,mission_page(),command_handler=web_command,get_handler=web_get))
            print('Mission session token (web only): '+token,file=sys.stderr,flush=True)
        emit(dict(event='mission_ready',mission_id=manager.id,dry_run=dry,commands=['START','PAUSE','RESUME','ABORT','E_STOP']))
        next_log = next_preview = 0.
        status_interval = 1.
        last_sensor = None
        previous_state = manager.state
        last_curve_entry_frame = None
        encoder_offset = [0, 0]
        reported_phantom = [0, 0]
        start_static_frames = 0
        power = PowerMonitor(emit)
        if not dry:
            power.thread.start()
        stack.callback(power.close)
        previous_raw_counts = None
        camera_misses, camera_good_at = 0, None
        start_gate = StartBarGate(manager.require_start_marker,lambda image: observe_bars(
            image,profile['meters_per_pixel_x'],profile['meters_per_pixel_y'],marker_cfg))
        timer = rest_view = None
        try:
            while manager.state not in TERMINAL:
                slow = timer.slow() if timer else None
                if slow:
                    emit(dict(event='control_loop_slow',mission_id=manager.id,mission_state=manager.state.value,**slow))
                timer = LoopTimer()
                if manager.state == State.TURNING:
                    # Looking for the direction takes up to 0.2 s on the Pi. The motor
                    # lease (0.28 s) and the ESP32 still end a turn without new commands.
                    motor.enable(monotonic(),TURN_LEASE_S)
                elif manager.state == State.ARMING or manager.state in MOVING:
                    motor.enable(monotonic())
                try:
                    frame = reader.capture()
                    stamp = frame.metadata.get('ReceivedMonotonicNs')
                    if stamp is None or not 0 <= monotonic()-stamp/1e9 <= .18 or stamp == last_sensor:
                        raise CameraError('Stale camera frame')
                    last_sensor = stamp
                    timer.mark('camera')
                    vision,debug = pipeline.process(frame.bgr,stamp/1e9)
                    timer.mark('vision')
                    if camera_misses and camera_good_at is not None:
                        emit(dict(event='camera_frame_late',mission_id=manager.id,mission_state=manager.state.value,
                                  missed=camera_misses,gap_ms=round((stamp/1e9-camera_good_at)*1000)))
                    camera_misses, camera_good_at = 0, stamp/1e9
                except CameraError:
                    camera_misses += 1
                    with lock:
                        stop_requested = bool(emergency) or samples['fault'] is not None
                    if (not stop_requested and camera_good_at is not None
                            and camera_misses <= CAMERA_MISS_FRAMES and monotonic()-camera_good_at <= CAMERA_MISS_S):
                        # The serial worker and the ESP32 lease still limit how
                        # long the previous command stays in force.
                        sleep(.002)
                        continue
                    vision,debug = pipeline.fault('camera_fault'),None
                with lock:
                    data = dict(samples)
                    priority = list(emergency)
                    emergency.clear()
                now = monotonic()
                if args.allow_ptz_encoder_drift and data['encoder']:
                    stamp, encoder = data['encoder']
                    keys = ('left_count', 'right_count')
                    raw = tuple(encoder.get(key) for key in keys)
                    if all(type(value) is int and value >= 0 for value in raw):
                        stop_reference = 0 if manager.state == State.PREPARING_PTZ else data['stop']
                        stationary = Snapshot(now, service.state.value, service.pwm_capable,
                                              data['encoder'], data['telemetry']).stopped(stop_reference) if stop_reference is not None else False
                        if (manager.state in (State.PREPARING_PTZ, State.STATION_TASK, State.INSPECTING, State.END_TASK, State.RESETTING_PTZ)
                                and stationary and 0 <= now-stamp <= .35 and previous_raw_counts is not None):
                            delta = tuple(a-b for a,b in zip(raw, previous_raw_counts))
                            if all(value >= 0 for value in delta) and any(delta):
                                encoder_offset = [a+b for a,b in zip(encoder_offset, delta)]
                                emit(dict(event='ptz_encoder_drift_ignored', raw_counts=raw, delta=delta,
                                          mission_state=manager.state.value))
                        previous_raw_counts = raw
                        data['encoder'] = (stamp, dict(encoder, **dict(zip(keys, (a-b for a,b in zip(raw,encoder_offset))))))
                path = tracker.update(vision,now,encoder_speed(data['telemetry'],data['encoder'],now))
                now = monotonic()
                state = service.state
                if dry and motor.virtual_armed and state == SerialState.LOCKED:
                    state = SerialState.ARMED
                if dry and data['telemetry'] and any(data['telemetry'][1].get(k) for k in ('armed','left_pwm','right_pwm')):
                    data['fault'] = 'unexpected_motion_in_dry_run'
                ready = debug is not None and 0 <= now-vision.timestamp_monotonic <= .18
                image = debug.original if ready else None
                if manager.state == State.IDLE:
                    start_gate.update(now,image)
                current_arc = navigator.segments[navigator.index].kind == 'ARC'
                # The front-mounted camera can see the first bar after a curve
                # before the axle reaches the exit. Observe the final arc portion.
                arc_exit_scan = current_arc and navigator.status.get('corner_progress',0.) >= mission_cfg['marker_scan_arc_exit_fraction']
                # A turning car sweeps over bars that belong to the route it has finished.
                marker_scan = (not current_arc or arc_exit_scan) and not manager.turning
                turn_view = None
                if manager.state in TURN_STATES and manager.half_turn.needs_view:
                    near = manager.half_turn.near(now)
                    turn_view = find_direction(image,profile['meters_per_pixel_x'],profile['meters_per_pixel_y'],near,
                                               line=not manager.half_turn.bars_only and (
                                                   near is not None or vision.frame_id % 2 == 0 or manager.state == State.TURN_STOPPING),
                                               offset=manager.state == State.TURN_STOPPING,
                                               # START has one bar; once the line is found, only follow the line.
                                               bars=near is None or manager.half_turn.source != 'LINE'
                                               or manager.state == State.TURN_STOPPING)
                if manager.state == State.TURN_STOPPING and image is not None:
                    manager.half_turn.bars = len(observe_bars(image,profile['meters_per_pixel_x'],profile['meters_per_pixel_y'],marker_cfg).bars)
                suspected_guard = marker_guard.marker_suspected(
                    debug.binary_clean if ready else None,calibration.width_at(.5),
                    grayscale=debug.grayscale if ready else None,scanlines=vision.scanline_results)
                entry_evidence = False
                if (marker_scan and ready and not suspected_guard
                        and not getattr(getattr(monitor,'sequence',None),'ready',False)):
                    entry_evidence = navigator.straight_observation(vision,path,now,image,calibration.width_at(.5)) is not None
                marker = monitor.update(vision.frame_id,image if marker_scan else None,data['encoder'],now,int(manager.returning),
                                        manager.state != State.IDLE,True,frame_timestamp=vision.timestamp_monotonic,
                                        entry_evidence=entry_evidence)
                if manager.state in (State.PREPARING_PTZ,State.PRECHECK,State.ARMING) and not manager.served and not manager.returning and not manager.turning:
                    bars = marker.get('visible_bars') or 0
                    start_static_frames = start_static_frames+1 if bars == 1 else 0 if bars > 1 else start_static_frames
                    if (start_static_frames >= START_STATIC_FRAMES and manager.state == State.ARMING
                            and not manager.start_marker_seen):
                        # The car stands on a single bar. Reading it at rest is
                        # stronger evidence than passing it while accelerating.
                        manager.start_marker_seen = True
                        emit(dict(event='start_marker_seen_at_rest',mission_id=manager.id,frames=start_static_frames))
                observed = marker.get('event')
                suspected = bool(marker.get('visible_bars')) or suspected_guard
                navigation_ready = ready and bool(marker.get('ready'))
                # The active navigator already validates line and target support.
                # Additional precheck geometry is needed only while preparing ARM.
                if ready and not navigation_ready and manager.state in (State.IDLE,State.PRECHECK,State.ARMING,State.PAUSED):
                    line = navigator.straight_observation(vision,path,now,image,calibration.width_at(.5))
                    if line is not None:
                        navigation_ready = True
                    else:
                        target,_ = navigator.late_vision_curvature(vision,path,now,False,image,calibration.width_at(.5))
                        navigation_ready = target is not None
                # END bars can cover the line at S06. After a second at rest, the bars
                # and any bare piece of line are enough to leave the station.
                if (ready and not navigation_ready and manager.state == State.PRECHECK and manager.served
                        and now-manager.entered > 1.):
                    rest_view = find_direction(image,profile['meters_per_pixel_x'],profile['meters_per_pixel_y'],offset=True)
                    if rest_view is not None and abs(rest_view[2]) <= .35:
                        navigation_ready = True
                elif manager.state not in (State.PRECHECK,State.ARMING):
                    rest_view = None
                snapshot = Snapshot(now,state.value,data['hello'] if dry else service.pwm_capable,
                                    data['encoder'],data['telemetry'],motor.stop_at if dry else data['stop'],
                                    motor.arm_at if dry else data['arm'],ready,navigation_ready,data['fault'])
                if ptz_task:
                    stopped_for_ptz = (manager.state in (State.PREPARING_PTZ,State.STATION_TASK,State.INSPECTING,State.END_TASK,State.RESETTING_PTZ)
                                       and not motor.blocked() and manager.stopped_for_ptz(snapshot))
                    ptz_task.update(now,state == SerialState.LOCKED,stopped_for_ptz)
                if priority:
                    if 'E_STOP' in priority:
                        manager.abort(now,True)
                    elif 'ABORT' in priority:
                        manager.abort(now)
                    else:
                        manager.pause(now)
                    while True:
                        try:
                            commands.get_nowait()
                        except Empty:
                            break
                    with lock:
                        if not emergency:
                            motor.operator_inhibit.clear()
                else:
                    try:
                        command, payload = commands.get_nowait()
                    except Empty:
                        command = None
                    if command == 'START' or (command == 'GOTO' and manager.state == State.IDLE):
                        if ptz_task:
                            try:
                                ptz_task.configure_scan(payload.get('z'))
                            except ValueError as error:
                                command_feedback['message'] = str(error)
                                command = None
                        blocker = manager.precheck_blocker(snapshot) or start_gate.blocker()
                        if command and blocker:
                            emit(dict(event='mission_start_rejected', reason=blocker, frame_id=vision.frame_id))
                            command_feedback['message'] = blocker
                        elif command == 'GOTO' and manager.start(now,payload.get('station')):
                            command_feedback['message'] = f"Xe sẽ chạy tới trạm {payload['station']}."
                        elif command == 'START' and manager.start(now):
                            routes.begin(manager.id)
                            command_feedback['message'] = 'Đã bắt đầu kiểm tra điều kiện chuyến.'
                    elif command in ('GOTO','GO_HOME'):
                        target = payload.get('station')
                        command_feedback['message'] = (
                            (f'Xe sẽ chạy tiếp tới trạm {target}.' if target else 'Xe đang về START.')
                            if manager.leave_inspection(now,target) else 'Chưa thể rời trạm lúc này.')
                    elif command == 'PTZ_POSE':
                        accepted = ptz_task is not None and manager.state == State.INSPECTING and ptz_task.set_inspect_pose(
                            payload['pan'],payload['z'])
                        command_feedback['message'] = (f"Đang đưa camera tới Pan {payload['pan']}°, Z {payload['z']} mm."
                                                       if accepted else 'Chưa thể điều khiển camera lúc này.')
                    elif command == 'TURN':
                        if ptz_task:
                            try:
                                ptz_task.configure_scan(payload.get('z'))
                            except ValueError as error:
                                command_feedback['message'] = str(error)
                                command = None
                        blocker = manager.turn_blocker(snapshot)
                        if command and blocker:
                            command_feedback['message'] = blocker
                        elif command and manager.start_turn(snapshot):
                            command_feedback['message'] = 'Đã nhận lệnh quay đầu.'
                    elif command == 'RESET_PTZ':
                        command_feedback['message'] = (
                            'Đã nhận yêu cầu khôi phục PTZ.' if manager.reset_ptz(snapshot) else
                            'PTZ chưa đủ điều kiện khôi phục. Kiểm tra xe đứng yên, công tắc và trạng thái PTZ.')
                    elif command == 'RESUME':
                        command_feedback['message'] = ('Đã tiếp tục chuyến.' if manager.resume(snapshot)
                                                       else 'Chưa thể tiếp tục: chuyến chưa tạm dừng hoặc chưa xác nhận dừng.')
                    elif command in ('PAUSE','ABORT','E_STOP'):
                        command_feedback['message'] = 'Đã nhận lệnh ' + command + '.'
                if plant:
                    if manager.state == State.INSPECTING and not ptz_task.leaving:
                        plant.start()
                    elif plant.active:
                        plant.stop()
                timer.mark('observe')
                state_before_tick = manager.state
                if manager.state == State.END_STOPPING:
                    # Include the roll-out in the direction used before the half turn.
                    navigator.sample(data['encoder'],data['telemetry'],now)
                manager.tick(snapshot,observed,clearance=bool(marker.get('ready') and not marker.get('pending')),turn_view=turn_view,
                             bars_ahead=bars_ahead(marker),
                             line_heading=stop_heading(navigator) if manager.state == State.END_STOPPING else None)
                if state_before_tick == State.TURN_STOPPING != manager.state and image is not None:
                    # Keep the view that decided the turn; it explains a refusal later.
                    cv2.imwrite(str(args.output/'diagnostics'/f'half-turn-{manager.half_turn.attempt}-{manager.state.value}.png'),image)
                motion_entry_frame = entered_motion_state(state_before_tick,manager.state)
                if observed and observed.get('event') == 'marker_rejected' and previous_state in MOVING:
                    emit(dict(mission_id=manager.id,mission_state=manager.state.value,**observed))
                    if (len(observed.get('bar_centers_m',())) >= 2 and manager.state in MOVING
                            and not manager.leaving_end):
                        manager.fault(now,'marker_cluster_unconfirmed')
                if observed and previous_state in MOVING:
                    monitor.acknowledge()
                if manager.state == State.ARMING and previous_state != State.ARMING:
                    # Reset only the motion timing after a confirmed stop. Retain
                    # marker identity and an interrupted arc's odometry baseline.
                    navigator.wheel_started_at = [None,None]
                    navigator.last_progress = [now,now]
                    navigator.integral = [0.,0.]
                    navigator.correction = [0.,0.]
                    if navigator.segments[navigator.index].kind != 'ARC':
                        exiting = manager.arm_destination == State.STATION_EXIT
                        # The route looks the same from END: two stations, a left curve, two stations, a right curve.
                        leg_cfg = dict(cfg, after_s02=exiting and len(manager.leg_stations) == 2,
                                       after_s04=exiting and len(manager.leg_stations) == 4)
                        navigator = ExperimentalCornerController(leg_cfg,segments,curves,dry_run=dry,dynamic=True)
                        if manager.returning and not manager.returned and manager.half_turn.view:
                            # Bars cover most of the first pictures: start from the line seen at rest.
                            navigator.remember_line(*manager.half_turn.view)
                        elif rest_view is not None:
                            navigator.remember_line(rest_view[1],rest_view[2])
                    navigator.prepared = True
                decision = None
                motion_publish_skipped = motion_entry_frame
                if manager.state in MOVING and not motion_entry_frame:
                    marker_mode = bool(marker.get('pending') or suspected) or manager.state == State.STATION_EXIT
                    marker_speed = marker_cfg['approach_mps'] if marker_mode else None
                    if marker.get('confirmed_bar_count',0) >= 1:
                        marker_speed = min(marker_cfg['approach_mps'],mission_cfg['marker_final_approach_mps'])
                    decision = navigator.plan(vision,path,now,state,encoder_sample=data['encoder'],telemetry_sample=data['telemetry'],
                                              marker_suspected=suspected,frame=image,
                                              expected_width=calibration.width_at(.5),marker_ready=navigation_ready,
                                              marker_speed=marker_speed,
                                              marker_kick=(marker_cfg['startup_pwm'],marker_cfg['startup_s']) if marker_mode else None,
                                              marker_status=marker)
                    publish_now = monotonic()
                    publish_age_limit = service.motion_age_s - .02
                    if (decision.stop_reason is not None or not any(decision.target_pwm)
                            or fresh_motion_frame(vision.timestamp_monotonic,publish_now,publish_age_limit)):
                        manager.publish(decision,vision.frame_id,vision.timestamp_monotonic,publish_now)
                    else:
                        motion_publish_skipped = True
                    entry = navigator.status.get('dynamic_curve_entry')
                    if entry and entry['confirmation_frame_id'] != last_curve_entry_frame:
                        last_curve_entry_frame = entry['confirmation_frame_id']
                        emit(dict(event='mission_curve_entry',mission_id=manager.id,frame_id=vision.frame_id,
                                  direction=navigator.status.get('arc_direction'),**entry))
                turn_duty = None
                if manager.state == State.TURNING and state_before_tick == State.TURNING:
                    publish_now = monotonic()
                    if fresh_motion_frame(vision.timestamp_monotonic,publish_now,service.motion_age_s-.02):
                        turn_duty = manager.drive_turn(snapshot,turn_view,vision.frame_id,vision.timestamp_monotonic,publish_now)
                        if any(turn_duty):
                            # A burst can end between two 5 Hz telemetry samples.
                            with lock:
                                encoder_guard.power(publish_now,*turn_duty)
                    else:
                        motion_publish_skipped = True
                timer.mark('drive')
                previous_state = manager.state
                telemetry = data['telemetry'][1] if data['telemetry'] else {}
                stopped = manager.state == State.FAULT_STOP
                stop_key = (manager.id, manager.state.value, manager.reason)
                if manager.state in (State.FAULT_STOP, State.PAUSED, State.ABORTED) and last_stop_saved_key != stop_key:
                    last_stop = dict(time=datetime.now().astimezone().isoformat(timespec='seconds'),
                                     mission_id=manager.id,state=manager.state.value,reason=manager.reason,
                                     distance_m=manager.distance,encoder_counts=list(snapshot.counts() or ()),
                                     actual_velocity=list(navigator.status.get('actual_velocity') or ()),
                                     vision_state=vision.tracking_state.value,vision_confidence=vision.confidence,
                                     path_state=path.geometry.path_state.value,marker_status=marker)
                    try:
                        write_last_stop(args.last_stop_file,last_stop)
                    except OSError as error:
                        emit(dict(event='last_stop_write_failed',mission_id=manager.id,reason=type(error).__name__))
                    last_stop_saved_key = stop_key
                lookahead_target = None
                if path.lookahead is not None:
                    lookahead_target = dict(x_px=round(path.lookahead.image_xy[0],1),
                                            y_px=round(path.lookahead.image_xy[1],1),
                                            distance_m=round(path.lookahead.distance,3))
                status = dict(mode=args.mode,state='streaming',mission_id=manager.id,mission_state=manager.state.value,
                              mission_reason=manager.reason,station_id=manager.station,distance_m=manager.distance,
                              stations_served=len(manager.served),returning=manager.returning,stations_passed_back=len(manager.returned),frame_id=vision.frame_id,camera_timestamp=vision.timestamp_monotonic,
                              vision_state=vision.tracking_state.value,vision_confidence=vision.confidence,
                              path_state=path.geometry.path_state.value,serial_state=state.value,encoder_counts=snapshot.counts(),
                              applied_pwm=[telemetry.get('left_pwm'),telemetry.get('right_pwm')],
                              target_pwm=decision.target_pwm if decision else list(turn_duty or (0,0)),fault=telemetry.get('fault'),
                              navigation=navigator.status,marker_status=marker,marker_suspected=suspected,
                              lookahead_target=lookahead_target,last_stop=last_stop,
                              motion_publish_skipped=motion_publish_skipped,
                              marker_scan_enabled=marker_scan,
                              frame_age_ms=round((monotonic()-vision.timestamp_monotonic)*1000,2),field_stop_triggered=stopped,
                              serial_telemetry_age_ms=round((monotonic()-data['telemetry'][0])*1000,2) if data['telemetry'] else None,
                              encoder_age_ms=round((monotonic()-data['encoder'][0])*1000,2) if data['encoder'] else None)
                if ptz_task:
                    ptz_status = ptz_task.last_status or {}
                    status['station_ptz'] = dict(stage=ptz_task.stage,status=ptz_task.status,
                        ready_for_drive=ptz_task.ready_for_drive,ptz_state=ptz_status.get('ptz_state'),
                        z_min=ptz_status.get('z_min'),z_max=ptz_status.get('z_max'),
                        held=ptz_status.get('held'),prepared=ptz_task.prepared,
                        protocol_error=ptz_status.get('error'),home_phase=ptz_status.get('home'),
                        stable=ptz_status.get('stable'),minor=ptz_status.get('minor'),
                        pan=ptz_status.get('pan_estimated'),z=ptz_status.get('z_estimated_mm'))
                status['start_blocker'] = (manager.precheck_blocker(snapshot) or start_gate.blocker()) if manager.state == State.IDLE else None
                status['inspection'] = dict(active=manager.inspection,target=manager.inspect_target,next=manager.next_targets,
                                            moving=bool(ptz_task and ptz_task.inspecting and ptz_task.stage != 'INSPECT'),
                                            leaving=bool(ptz_task and ptz_task.inspecting and ptz_task.leaving))
                status['turn_blocker'] = manager.turn_blocker(snapshot) if manager.state == State.IDLE else None
                if manager.turning:
                    status['half_turn'] = manager.half_turn.status
                status['ptz_reset_blocker'] = manager.reset_ptz_blocker(snapshot)
                status['command_feedback'] = command_feedback['message']
                with lock:
                    status['encoder_phantom_pulses'] = list(phantom)
                if status['encoder_phantom_pulses'] != reported_phantom:
                    reported_phantom = status['encoder_phantom_pulses']
                    emit(dict(event='encoder_phantom_pulses',mission_id=manager.id,mission_state=manager.state.value,
                              removed_total=reported_phantom))
                status['pi_throttled'] = None if power.flags is None else hex(power.flags)
                if power.low:
                    status['command_feedback'] += ' CẢNH BÁO: Pi đang thiếu điện, hãy đổi nguồn hoặc sạc pin trước khi chạy.'
                if stopped:
                    with lock:
                        status['serial_history'] = list(serial_history)
                    status['motion_rejection'] = motor.last_rejection
                timer.mark('status')
                recorder.observe(status,vision,debug,path)
                timer.mark('recorder')
                if preview and (now >= next_preview or stopped):
                    preview.submit(status,debug,vision,path)
                    next_preview = now+.1
                if now >= next_log or stopped:
                    emit(dict(event='mission_status',**status))
                    next_log = now+status_interval
        except KeyboardInterrupt:
            manager.abort(monotonic())
        except Exception as error:
            manager.fault(monotonic(),'mission_runtime_error')
            emit(dict(event='mission_runtime_error',mission_id=manager.id,reason=str(error)))
        finally:
            motor.disable()
            if not dry:
                if manager.state not in TERMINAL:
                    service.stop('mission_exit')
                # Outside the control loop, keep the serial worker alive for the
                # final STOP/E_STOP response before closing the device.
                deadline = monotonic()+1.
                while monotonic() < deadline:
                    with lock:
                        requested_at = manager.stop_requested_at if manager.stop_requested_at is not None else manager.entered
                        confirmed = samples['stop'] is not None and samples['stop'] >= requested_at
                        telemetry = samples['telemetry']
                    if ptz_task:
                        if (args.ptz_hold_pose and manager.state != State.COMPLETED and (ptz_task.prepared or ptz_task.manual_pose_held)
                                and ptz_task.stage == 'IDLE' and confirmed and telemetry
                                and not telemetry[1].get('armed') and telemetry[1].get('left_pwm') == telemetry[1].get('right_pwm') == 0):
                            ptz_task.prepared = False
                            ptz_task.manual_pose_held = False
                            ptz_task.request_cancel(monotonic())
                        ptz_task.update(monotonic(),service.state==SerialState.LOCKED,False)
                    if confirmed and telemetry and not telemetry[1].get('armed') and telemetry[1].get('left_pwm') == telemetry[1].get('right_pwm') == 0 and (not ptz_task or ptz_task.cancel_confirmed):
                        break
                    sleep(.02)
                emit(dict(event='mission_terminal_stop',mission_id=manager.id,stop_confirmed=confirmed,
                          pwm_zero=bool(telemetry and telemetry[1].get('left_pwm') == telemetry[1].get('right_pwm') == 0)))
            try:
                # A failed half turn after END does not spoil a finished inspection.
                if manager.inspection_done:
                    routes.finish(State.COMPLETED.value,'end_confirmed')
                else:
                    routes.finish(manager.state.value,manager.reason)
            except OSError as error:
                emit(dict(event='route_write_failed',mission_id=manager.id,reason=type(error).__name__))
            if analyzer:
                analyzer.retry_pending()
            (args.output/'summary.json').write_text(json.dumps(manager.summary(monotonic()),indent=2),encoding='utf-8')
    return 0 if manager.state == State.COMPLETED else 1


if __name__ == '__main__':
    raise SystemExit(main())
