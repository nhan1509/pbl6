"""Authenticated HTTP bridge for the PBL6 Flutter app and Phase 8 mission.

The bridge owns no hardware. It polls the app outbox and exchanges JSON over
HTTP; callers still route every accepted motion command through MissionManager.
"""
from __future__ import annotations

import base64
import json
import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from queue import Empty, Full, Queue
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid5

LOG = logging.getLogger(__name__)
MISSION_COMMANDS = {"BAT_DAU_CHUYEN": "START", "TAM_DUNG": "PAUSE",
                   "TIEP_TUC": "RESUME", "DUNG": "ABORT", "RESET_PTZ": "RESET_PTZ", "tu_the": "SET_PTZ"}


def translate_command(job):
    """Return a manager command or a user-safe rejection reason."""
    if job.command == "HUY_VA_VE":
        return None, "Automatic return to START is not supported; DUNG stops the mission here."
    if job.command == "DI_DEN_TRAM":
        return None, "Direct station selection is unsupported; stations are served in observed marker order."
    if job.command in ("home", "chup", "quet", "DAT_Z_QUET"):
        return None, "Manual PTZ command is not available while the mission bridge owns the Phase 9 station sequence."
    command = MISSION_COMMANDS.get(job.command)
    if command is None:
        return None, "Unsupported app command; no action was issued."
    if command == "RESET_PTZ" and job.payload.get("confirmed") is not True:
        return None, "Confirm PTZ clearance before reset."
    if command == "SET_PTZ":
        axes = (("pan", 180), ("z", 150))
        for axis, maximum in axes:
            value = job.payload.get(axis)
            if type(value) not in (int, float) or not 0 <= value <= maximum or value != int(value):
                return None, "Enter whole degrees for Pan (0–180) and whole millimeters for Z (0–150)."
    if command != "START":
        return command, None
    route = job.payload.get("tram")
    if not isinstance(route, list) or not route or len(route) > 100 or not all(isinstance(v, str) for v in route):
        return None, "Route must be S01,S02,... in order; this MissionManager follows every observed station marker."
    normalized = []
    for value in route:
        station = value.strip().upper()
        if station.startswith("TRAM_"):
            station = "S" + station[5:]
        normalized.append(station)
    if normalized != [f"S{i:02d}" for i in range(1, len(normalized) + 1)]:
        return None, "Route must be S01,S02,... in order; this MissionManager follows every observed station marker."
    if "z" in job.payload:
        z_mm = job.payload["z"]
        if type(z_mm) is not int or not 0 <= z_mm <= 150:
            return None, "Mission scan requires integer Z 0..150 mm."
    return command, None


@dataclass(frozen=True)
class AppJob:
    job_id: str
    command: str
    payload: dict


def _checked_config(path):
    data = json.loads(open(path, encoding="utf-8").read())
    for name in ("api_key", "vehicle_id", "backend_url"):
        if not isinstance(data.get(name), str) or not data[name].strip():
            raise ValueError(f"Missing app bridge setting: {name}")
    if data["backend_url"].startswith("SET_TO_"):
        raise ValueError("Set backend_url in the protected Pi app bridge config")
    if urlsplit(data["backend_url"]).scheme not in ("http", "https"):
        raise ValueError("backend_url must use HTTP or HTTPS")
    return data


class AppApi:
    def __init__(self, config, timeout_s=2.0):
        self.base = config["backend_url"].rstrip("/")
        self.api_key = config["api_key"]
        self.vehicle_id = config["vehicle_id"]
        self.timeout_s = timeout_s

    def post(self, path, body):
        url = self.base + path + "?" + urlencode({"vehicle_id": self.vehicle_id})
        request = Request(url, data=json.dumps(body, allow_nan=False).encode(), method="POST",
                          headers={"Authorization": "Bearer " + self.api_key,
                                   "Content-Type": "application/json",
                                   "Accept": "application/json"})
        with urlopen(request, timeout=self.timeout_s) as response:
            raw = response.read(1_000_001)
            if len(raw) > 1_000_000:
                raise ValueError("App API response exceeded limit")
            return json.loads(raw) if raw else None

    def next_job(self):
        job = self.post("/api/nhan_lenh", {})
        if job is None:
            return None
        if not isinstance(job, dict) or not isinstance(job.get("id"), str) or not isinstance(job.get("lenh"), dict):
            raise ValueError("Malformed app job")
        command = job["lenh"].get("loai")
        if not isinstance(command, str):
            raise ValueError("Malformed app command")
        return AppJob(job["id"], command, job["lenh"])

    def status(self, payload):
        return self.post("/api/robot", payload)

    def result(self, job_id, *, result=None, error=None, mission_id=None):
        body = {"id": job_id, "ket_qua": result or {}}
        if error:
            body["loi"] = error
        if mission_id:
            body["ma_chuyen"] = mission_id
        return self.post("/api/ket_qua", body)

    def live_demand(self):
        data = self.post("/api/live/yeu_cau", {})
        return isinstance(data, dict) and data.get("bat") is True

    def live_frame(self, jpeg):
        if not isinstance(jpeg, bytes) or len(jpeg) > 300_000:
            return False
        return self.post("/api/live/frame", {"jpeg": base64.b64encode(jpeg).decode("ascii")})

    def station_image(self, image_id, image, metadata, detections, inference_ms, mission_id=None):
        body = {
            "id": image_id,
            "ket_qua": {"anh": [{"anh_id": image_id, "time": metadata["captured_at_unix"],
                                   "doi_tuong": detections, "anh_goc_base64": base64.b64encode(image).decode("ascii"),
                                   "tram": metadata["station"], "ben": metadata["preset"],
                                   "preset": metadata["preset"],
                                   "model": {"name": "A00_int8_640", "version": metadata.get("model_version", "unknown")},
                                   "thoi_gian_ms": {"inference": inference_ms},
                                   "ptz": {k: metadata.get(k) for k in
                                           ("pan_estimated", "z_estimated_mm")}}]}}
        if metadata.get('mock_healthy') is True:
            image_data = body['ket_qua']['anh'][0]
            image_data.update(mo_phong=True, mock_label='healthy', doi_tuong=[])
            image_data.pop('model')
            image_data.pop('thoi_gian_ms')
        if mission_id:
            body["ma_chuyen"] = mission_id
        return self.post("/api/ket_qua", body)


def app_robot_payload(status, *, z_homed=False, pose_ready=None, mode="AUTONOMOUS_FIELD"):
    """Map only observed Phase 8 fields; absent values stay absent/unknown."""
    pwm = status.get("applied_pwm")
    pwm_zero = isinstance(pwm, list) and len(pwm) == 2 and pwm == [0, 0]
    serial = status.get("serial_state")
    fault = status.get("fault")
    camera_fresh = (status.get("state") == "streaming" and
                    isinstance(status.get("frame_age_ms"), (int, float)) and
                    0 <= status["frame_age_ms"] <= 250)
    encoder_fresh = (isinstance(status.get("encoder_age_ms"), (int, float)) and
                     0 <= status["encoder_age_ms"] <= 350 and
                     isinstance(status.get("encoder_counts"), (list, tuple)) and len(status["encoder_counts"]) == 2)
    telemetry_fresh = (isinstance(status.get("serial_telemetry_age_ms"), (int, float)) and
                       0 <= status["serial_telemetry_age_ms"] <= 350)
    held = serial == "LOCKED" and pwm_zero and fault in (None, "NONE") and telemetry_fresh
    state = status.get("mission_state")
    names = {"NAVIGATING": "DANG_DI", "STATION_EXIT": "DANG_DI",
             "STATION_TASK": "DANG_CAMERA", "PREPARING_PTZ": "DANG_CAMERA",
             "END_TASK": "DANG_CAMERA", "RESET_STOPPING": "DANG_CAMERA", "RESETTING_PTZ": "DANG_CAMERA", "PAUSED": "TAM_DUNG",
             "COMPLETED": "COMPLETED", "ABORTED": "STOPPED",
             "FAULT_STOP": "LOI_STOP"}
    out = {
        "trang_thai": names.get(state, "SAN_SANG" if held and camera_fresh else "DANG_KHOI_DONG"),
        "xe_san_sang": bool(held and camera_fresh and encoder_fresh and (z_homed if pose_ready is None else pose_ready) and fault in (None, "NONE") and state in (None,"IDLE")),
        "goc_z_da_xac_nhan": bool(z_homed),
        "ptz_axes": ["pan", "z"],
        "esp32": {"held": bool(held), "quiet": bool(held),
                  "fault": None if fault in (None, "NONE") else fault,
                  "mode": serial or "UNKNOWN"},
        "nguon_trang_thai": "phase8_mission",
        "mission": {k: status.get(k) for k in
                    ("mission_id", "mission_state", "mission_reason", "station_id",
                     "distance_m", "stations_served")},
        "camera": {"state": status.get("state"), "frame_id": status.get("frame_id"),
                   "fresh": bool(camera_fresh)},
        "che_do": mode,
        "fault": fault,
    }
    if isinstance(status.get("encoder_counts"), (list, tuple)):
        out["encoder_counts"] = list(status["encoder_counts"])
    if isinstance(status.get("station_ptz"), dict):
        out["ptz"] = {k: status["station_ptz"].get(k) for k in
                      ("stage", "status", "ready_for_drive", "ptz_state", "z_min", "z_max")}
    return out


class AppMissionBridge:
    """Single worker for HTTP; main loop exchanges status/jobs through queues."""
    def __init__(self, config_path, *, live_camera=None, poll_s=.25, status_s=1.0):
        cfg = _checked_config(config_path)
        self.api = AppApi(cfg)
        self.live_camera = live_camera
        self.poll_s, self.status_s = poll_s, status_s
        self.jobs = Queue(maxsize=16)
        self.results = Queue(maxsize=32)
        self.images = Queue(maxsize=32)
        self._status_lock = threading.Lock()
        self._latest_status = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="pbl6-app-bridge", daemon=True)
        self._last_error_log = 0.0
        self._last_status = 0.0
        self._last_live = 0.0
        self._pending_result = None
        self._pending_image = None
        self._mission_id = None

    def start(self):
        self._thread.start()

    def close(self):
        deadline = time.monotonic() + 3.0
        while self.results.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(.05)
        self._stop.set()
        self._thread.join(timeout=2.5)

    def submit_status(self, payload):
        with self._status_lock:
            self._latest_status = dict(payload)

    def submit_result(self, job_id, *, result=None, error=None, mission_id=None):
        item = (job_id, result, error, mission_id)
        try:
            self.results.put_nowait(item)
        except Full as exc:
            raise RuntimeError("PBL6 app result queue is full") from exc

    def submit_station_image(self, capture, mission_id=None):
        path = Path(capture["path"])
        if not path.is_file() or path.stat().st_size <= 0 or path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Station image is empty or exceeds the app image limit")
        stable = "pbl6-app-image:" + ":".join(str(capture[k]) for k in
                                                  ("session", "station", "preset"))
        detections = list(capture.get("detections", []))
        inference_ms = float(capture.get("inference_ms", 0.0))
        item = (uuid5(NAMESPACE_URL, stable).hex, path, dict(capture), detections, inference_ms, mission_id)
        try:
            self.images.put_nowait(item)
        except Full as exc:
            raise RuntimeError("PBL6 app image queue is full") from exc

    def wait_images(self, timeout_s=120.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if self.images.unfinished_tasks == 0 and self._pending_image is None:
                return True
            time.sleep(.05)
        return self.images.unfinished_tasks == 0 and self._pending_image is None

    def set_mission_id(self, mission_id):
        # App BAT_DAU_CHUYEN job ID is also the backend Mission UUID.
        self._mission_id = mission_id

    @property
    def mission_id(self):
        return self._mission_id

    def _log_failure(self, error):
        now = time.monotonic()
        if now - self._last_error_log >= 5.0:
            LOG.warning("PBL6 app bridge HTTP failure type=%s", type(error).__name__)
            self._last_error_log = now

    def _live(self):
        if self.live_camera is None or time.monotonic() - self._last_live < 1.0:
            return
        self._last_live = time.monotonic()
        if self.api.live_demand():
            jpeg = self.live_camera()
            if jpeg:
                self.api.live_frame(jpeg)

    def _run(self):
        while not self._stop.is_set():
            now = time.monotonic()
            try:
                # Keep command/status polling ahead of potentially large photo
                # uploads so station images cannot starve mission control.
                job = self.api.next_job()
                if job:
                    try:
                        self.jobs.put_nowait(job)
                    except Full:
                        self.api.result(job.job_id, error="Pi command queue is full; no action was issued.")
                if now - self._last_status >= self.status_s:
                    with self._status_lock:
                        snapshot = self._latest_status
                    if snapshot is not None:
                        self.api.status(snapshot)
                        self._last_status = now
                self._live()
                if self._pending_result is None:
                    try:
                        self._pending_result = self.results.get_nowait()
                    except Empty:
                        pass
                if self._pending_result is not None:
                    result = self._pending_result
                    try:
                        self.api.result(result[0], result=result[1], error=result[2], mission_id=result[3])
                    except HTTPError as error:
                        if error.code < 500:
                            LOG.warning("PBL6 app result rejected HTTP=%d", error.code)
                            self._pending_result = None
                            self.results.task_done()
                        else:
                            raise
                    else:
                        self._pending_result = None
                        self.results.task_done()
                if self._pending_image is None:
                    try:
                        self._pending_image = self.images.get_nowait()
                    except Empty:
                        pass
                if self._pending_image is not None:
                    image = self._pending_image
                    try:
                        data = image[1].read_bytes()
                        if not data or len(data) > 8 * 1024 * 1024:
                            raise ValueError("Station image is empty or exceeds the app image limit")
                        self.api.station_image(image[0], data, image[2], image[3], image[4], image[5])
                    except HTTPError as error:
                        if error.code < 500:
                            LOG.warning("PBL6 app station image rejected HTTP=%d", error.code)
                            self._pending_image = None
                            self.images.task_done()
                        else:
                            raise
                    except (OSError, ValueError) as error:
                        LOG.warning("PBL6 app station image unavailable type=%s", type(error).__name__)
                        self._pending_image = None
                        self.images.task_done()
                    else:
                        self._pending_image = None
                        self.images.task_done()
            except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
                self._log_failure(error)
            self._stop.wait(self.poll_s)
