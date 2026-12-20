"""Read-only Phase 6 preview with a bounded, asynchronous JPEG renderer."""

from collections import deque
from threading import Event, Thread

import cv2
import numpy as np

from camera_debug import Preview
from path_simulate import render
from pbl6_edge.vision.debug import overlay


PAGE = """<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PBL6 · Kiểm thử tự hành</title>
<style>
body { background:#14191e; color:#edf1f5; font:1rem system-ui; max-width:1000px; margin:2rem auto; padding:0 1rem }
h1 { font-size:1.6rem }
figure { margin:1rem 0 }
img { display:block; width:100% }
figcaption { display:flex; justify-content:space-around; margin-top:.4rem; font-size:.875rem }
dl { display:grid; grid-template-columns:minmax(9rem,1fr) 2fr; gap:.5rem 1rem; background:#202830; padding:1rem }
dd { margin:0; font-variant-numeric:tabular-nums; overflow-wrap:anywhere }
</style>
<h1>Kiểm thử tự hành</h1>
<p id="connection" role="status">Đang kết nối…</p>
<figure id="camera" hidden>
  <img src="/stream.mjpg" alt="Ảnh scanline, mặt nạ nhị phân và đường tâm cùng điểm lookahead">
  <figcaption><span>Camera và scanlines</span><span>Mặt nạ</span><span>Đường tâm và lookahead</span></figcaption>
</figure>
<dl id="metrics"></dl>
<script>
const labels = {
  frame_id:'Frame', vision_state:'Vision', path_state:'Đường bám',
  heading_rad:'Heading (rad)', path_curvature_per_m:'Độ cong đường (1/m)',
  command_curvature_per_m:'Độ cong lệnh (1/m)',
  lookahead:'Lookahead (m)', vision_confidence:'Confidence',
  mode_label:'Chế độ lookahead', base_distance:'Bán kính cơ bản (m)',
  desired_distance:'Bán kính mong muốn (m)', observed_radius_intervals:'Khoảng bán kính quan sát (m)',
  selected_distance:'Bán kính đã chọn (m)', actual_distance:'Khoảng cách đích thực (m)',
  target_confidence:'Confidence điểm đích', reject_reason:'Lý do loại lookahead',
  velocity_used:'Dùng tốc độ encoder',
  target_support_rows:'Hàng ảnh hỗ trợ điểm đích',
  target_pwm:'PWM dự kiến (trái / phải)', applied_pwm:'PWM áp dụng (trái / phải)',
  encoder_counts:'Encoder (trái / phải)', serial_state:'Serial', safety_state:'An toàn',
  field_forward_corner:'Forward corner state / direction / distance / reject',
  planner_state:'Trạng thái điều khiển',
  stop_reason:'Lý do dừng hiện tại', last_stop_reason:'Lý do dừng gần nhất', fault:'Lỗi', lease_ms:'Lease còn lại (ms)',
  command_seq:'Số lệnh Serial', mock_seq:'Số lệnh mô phỏng',
  motor_control_owner:'Quyền điều khiển motor', recovery_state:'Trạng thái recovery',
  recovery_attempt:'Lần thử recovery', recovery_elapsed_ms:'Thời gian recovery (ms)',
  recovery_reverse_pulses:'Xung lùi', recovery_rotate_pulses:'Xung xoay tổng',
  recovery_forward_pulses:'Xung tiến', recovery_failure_reason:'Lý do recovery',
  recovery_reverse_mm_estimate:'Lùi ước tính (mm)', recovery_rotate_deg_estimate:'Xoay ước tính (°)',
  recovery_forward_mm_estimate:'Tiến ước tính (mm)', recovery_direction:'Hướng recovery',
  marker_suspected:'Nghi ngờ marker', last_valid_path:'Last Valid Path'
};
function format(value) {
  if (value == null) return '—';
  if (typeof value === 'boolean') return value ? 'Có' : 'Không';
  if (Array.isArray(value)) return value.map(format).join(' / ');
  if (typeof value === 'object') return JSON.stringify(value);
  return Number.isInteger(value) ? value : typeof value === 'number' ? value.toFixed(3) : value;
}
async function refresh() {
  const camera = document.getElementById('camera');
  try {
    const response = await fetch('/status.json', {cache:'no-store', signal:AbortSignal.timeout(2000)});
    if (!response.ok) throw Error();
    const data = await response.json();
    const debug = data.lookahead_debug || {};
    const fields = {...data, ...debug, mode_label: debug.mode};
    document.getElementById('connection').textContent = data.mode + ' · ' + data.state;
    camera.hidden = data.state !== 'streaming' || !data.frame_available;
    document.getElementById('metrics').replaceChildren(...Object.entries(labels).flatMap(([key,label]) => {
      const term = document.createElement('dt'), detail = document.createElement('dd');
      term.textContent = label; detail.textContent = format(fields[key]); return [term, detail];
    }));
  } catch {
    document.getElementById('connection').textContent = 'Mất kết nối với preview';
    document.getElementById('metrics').replaceChildren();
    camera.hidden = true;
  }
  setTimeout(refresh, 500);
}
refresh();
</script>
</html>""".encode()


class AutonomousPreview(Preview):
    def __init__(self, tracker, mode):
        super().__init__(state="starting", mode=mode, frame_available=False)
        self.tracker = tracker
        self.pending = deque(maxlen=1)
        self.changed = Event()
        self.stopping = Event()
        self.worker = Thread(target=self._render, daemon=True)

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, *_):
        self.stopping.set()
        self.changed.set()
        self.worker.join(timeout=1)

    def submit(self, status, debug=None, vision=None, path=None):
        self.pending.append((status, debug, vision, path))
        self.changed.set()

    def _render(self):
        while not self.stopping.is_set():
            self.changed.wait()
            self.changed.clear()
            if not self.pending or self.stopping.is_set():
                continue
            status, debug, vision, path = self.pending.popleft()
            if debug is None:
                self.update({**status, "frame_available": False}, clear_image=True)
                continue
            tracking = overlay(debug, vision)
            mask = cv2.cvtColor(debug.binary_clean, cv2.COLOR_GRAY2BGR)
            height = debug.original.shape[0]
            centerline = render(debug.original, vision, self.tracker, path)[:height]
            ok, data = cv2.imencode(".jpg", np.hstack((tracking, mask, centerline)))
            self.update({**status, "frame_available": ok}, data.tobytes() if ok else None,
                        clear_image=not ok)
