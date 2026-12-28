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
<title>PBL6 · Điều khiển và giám sát xe</title>
<style>
* { box-sizing:border-box }
body { background:#10151a; color:#edf1f5; font:16px/1.45 system-ui,sans-serif; max-width:1180px; margin:0 auto; padding:20px }
h1 { font-size:1.7rem; margin:.2rem 0 }
.sub { color:#aebbc7; margin:.2rem 0 1rem }
#connection { padding:.65rem .8rem; background:#202830; border-radius:.5rem; margin:.7rem 0 }
figure { margin:1rem 0; background:#050709; border:1px solid #36414b; border-radius:.65rem; overflow:hidden }
img { display:block; width:100%; max-height:72vh; object-fit:contain }
figcaption { display:flex; flex-wrap:wrap; gap:.5rem 1.4rem; padding:.65rem .8rem; color:#d9e2ea; font-size:.92rem }
#summary { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:.7rem; margin:1rem 0 }
.card { background:#202830; border:1px solid #303d48; border-radius:.55rem; padding:.75rem; min-width:0 }
.card b { display:block; color:#aebbc7; font-size:.82rem; font-weight:600; margin-bottom:.25rem }
.card span { font-size:1.03rem; font-weight:650; overflow-wrap:anywhere }
#stop-card { border-left:5px solid #42c980; background:#17251e; padding:1rem; border-radius:.5rem; margin:1rem 0 }
#stop-card.fault { border-left-color:#ff625f; background:#2b1d1e }
#stop-title { font-size:1.12rem; font-weight:750 }
#stop-detail { margin:.35rem 0 0; color:#e0e7ed }
#stop-code { display:block; color:#aebbc7; font: .82rem ui-monospace,monospace; margin-top:.4rem }
details { background:#202830; border-radius:.55rem; padding:.8rem 1rem }
summary { cursor:pointer; font-weight:650 }
dl { display:grid; grid-template-columns:minmax(10rem,1fr) 2fr; gap:.5rem 1rem; margin:.8rem 0 0 }
dt { color:#b9c5cf } dd { margin:0; font-variant-numeric:tabular-nums; overflow-wrap:anywhere }
@media (max-width:760px) { body {padding:12px} #summary {grid-template-columns:repeat(2,minmax(0,1fr))} #summary .card:last-child {grid-column:span 2} dl {grid-template-columns:1fr;gap:.15rem} dd {margin-bottom:.5rem} img {max-height:62vh} }
</style>
<h1>Giám sát và điều khiển xe PBL6</h1>
<p class="sub">Camera Jieli · nhận dạng vạch · tâm lookahead điều khiển</p>
<p id="connection" role="status">Đang kết nối…</p>
<figure id="camera" hidden>
  <img src="/stream.mjpg" alt="Luồng Jieli theo thời gian thực: scanline, mặt nạ và đường tâm có điểm khóa lookahead">
  <figcaption><span>Ảnh Jieli + scanline</span><span>Mặt nạ nhận dạng</span><span>Đường bám · dấu thập xanh là tâm khóa lookahead</span></figcaption>
</figure>
<section id="summary" aria-label="Trạng thái chính">
  <div class="card"><b>TRẠNG THÁI CHUYẾN</b><span id="run-state">Đang đọc…</span></div>
  <div class="card"><b>CAMERA / KHUNG HÌNH</b><span id="camera-state">Đang đọc…</span></div>
  <div class="card"><b>NHẬN DẠNG ĐƯỜNG</b><span id="line-state">Đang đọc…</span></div>
  <div class="card"><b>MARKER</b><span id="marker-state">Đang đọc…</span></div>
  <div class="card"><b>PWM TRÁI / PHẢI</b><span id="pwm-state">Đang đọc…</span></div>
</section>
<section id="stop-card" aria-live="polite">
  <div id="stop-title">Lý do dừng: đang đọc trạng thái</div>
  <p id="stop-detail">Thông tin sẽ cập nhật tự động.</p>
  <code id="stop-code"></code>
</section>
<details>
<summary>Chi tiết cảm biến, kết nối và điều khiển</summary>
<dl id="metrics"></dl>
</details>
<script>
const labels = {
  mission_state:'Trạng thái chuyến', mission_reason:'Mã lý do dừng', command_feedback:'Phản hồi lệnh',
  start_blocker:'Điều kiện chặn khởi động', turn_blocker:'Điều kiện chặn quay đầu', half_turn:'Chi tiết quay đầu', ptz_reset_blocker:'Điều kiện chặn khôi phục PTZ',
  station_id:'Trạm', returning:'Đang chạy về START', stations_passed_back:'Số trạm đã qua trên đường về', distance_m:'Quãng đường (m)', stations_served:'Số trạm đã xử lý',
  serial_state:'Trạng thái ESP32', applied_pwm:'PWM thực tế (trái / phải)', target_pwm:'PWM yêu cầu (trái / phải)',
  encoder_counts:'Encoder (trái / phải)', fault:'Lỗi ESP32', vision_state:'Trạng thái vision',
  vision_confidence:'Độ tin cậy vision', path_state:'Trạng thái đường bám', frame_id:'Frame camera',
  frame_age_ms:'Tuổi khung hình (ms)', serial_telemetry_age_ms:'Tuổi telemetry ESP32 (ms)',
  encoder_age_ms:'Tuổi dữ liệu encoder (ms)', marker_suspected:'Nghi ngờ marker', marker_status:'Chi tiết marker',
  lookahead_target:'Tọa độ tâm lookahead', navigation:'Chi tiết bộ điều khiển', station_ptz:'Trạng thái PTZ',
  last_stop:'Lần dừng gần nhất', motion_publish_skipped:'Đang chờ frame mới sau ARM'
};
const stateNames = {IDLE:'Chờ lệnh',PRECHECK:'Kiểm tra điều kiện',PREPARING_PTZ:'Đưa PTZ về vị trí',ARMING:'Chuẩn bị chạy',NAVIGATING:'Đang dò đường',STATION_STOPPING:'Dừng tại trạm',STATION_TASK:'Đang xử lý trạm',STATION_EXIT:'Rời trạm',INSPECTING:'Đang kiểm tra trạm',END_STOPPING:'Dừng tại END',END_TASK:'Cất PTZ',TURNING:'Đang quay đầu 180°',TURN_STOPPING:'Kiểm tra hướng sau khi quay',PAUSED:'Đã tạm dừng',RESET_STOPPING:'Đang dừng để reset',RESETTING_PTZ:'Đang khôi phục PTZ',COMPLETED:'Đã hoàn tất',FAULT_STOP:'Dừng do lỗi',ABORTED:'Đã hủy chuyến'};
const reasonNames = {
  straight_wheel_progress_asymmetry:'Lý do từ phiên cũ: lệch thời điểm xung encoder',
  vision_reacquire_unavailable:'Mất đường bám và không tìm lại được line',
  marker_cluster_unconfirmed:'Cụm marker chưa được xác nhận',
  encoder_startup_no_progress:'Encoder không ghi nhận bánh xe tiến triển lúc khởi động',
  motion_evidence_lost:'Mất dữ liệu xác nhận chuyển động',
  camera_fault:'Camera không cung cấp khung hình hợp lệ',
  camera_stale:'Khung hình camera quá cũ',
  stale_pwm_frame:'Khung PWM quá hạn',
  motion_rejected:'ESP32 từ chối lệnh chuyển động',
  zero_setpoint:'Bộ điều khiển yêu cầu PWM bằng 0',
  turn_line_not_found:'Quay đầu nhưng không thấy line hoặc cụm vạch',
  turn_line_not_centered:'Quay đầu xong nhưng xe chưa thẳng hướng với cụm vạch',
  inspection_ptz_failed:'Camera pan/Z báo lỗi khi đang kiểm tra trạm',
  station_motion_or_telemetry_invalid:'Bánh xe nhúc nhích hoặc mất dữ liệu khi đang dừng ở trạm',
  return_start_not_seen:'Đã về gần START nhưng camera không thấy vạch START',
  turn_wheel_stalled:'Bánh xe bị kẹt khi quay đầu',
  turn_timeout:'Quay đầu quá thời gian cho phép',
  turn_encoder_missing:'Mất dữ liệu encoder khi quay đầu',
  operator_pause:'Người vận hành tạm dừng',operator_abort:'Người vận hành hủy chuyến',
  emergency_stop:'Đã kích hoạt dừng khẩn',operator_reset:'Dừng để khôi phục PTZ'
};
function format(value) {
  if (value == null) return '—';
  if (typeof value === 'boolean') return value ? 'Có' : 'Không';
  if (Array.isArray(value)) return value.map(format).join(' / ');
  if (typeof value === 'object') return JSON.stringify(value);
  return Number.isInteger(value) ? value : typeof value === 'number' ? value.toFixed(3) : value;
}
function setText(id,value) { document.getElementById(id).textContent = value; }
async function refresh() {
  const camera = document.getElementById('camera');
  try {
    const response = await fetch('/status.json', {cache:'no-store', signal:AbortSignal.timeout(2000)});
    if (!response.ok) throw Error();
    const data = await response.json();
    const state=data.mission_state||'IDLE', activeReason=['FAULT_STOP','PAUSED','ABORTED'].includes(state)?(data.mission_reason||data.navigation?.stop_reason||null):null;
    const lastStop=data.last_stop||{}, reason=activeReason||lastStop.reason||null, evidence=activeReason?data:lastStop;
    const marker=data.marker_status||{}, pwm=data.applied_pwm||[];
    const cameraOk=data.state==='streaming'&&data.frame_available&&Number(data.frame_age_ms)<500;
    setText('connection',(data.mode||'FIELD')+' · '+(cameraOk?'Đang nhận hình realtime':'Camera chưa có khung hình mới')+' · cập nhật trạng thái mỗi 0,5 giây');
    camera.hidden=!cameraOk;
    setText('run-state',(stateNames[state]||state)+(data.returning&&state!=='IDLE'?' (đường về START)':''));
    setText('camera-state',cameraOk?'Tốt · '+Math.round(data.frame_age_ms)+' ms':'Mất / cũ');
    setText('line-state',(data.vision_state||'—')+' · '+(data.path_state||'—')+' · '+Math.round((data.vision_confidence||0)*100)+'%');
    setText('marker-state',`${marker.visible_bars??0} vạch thấy · ${marker.pending?'đang xác minh':'không chờ marker'}`);
    setText('pwm-state',pwm.map(v=>v==null?'—':Math.round(v)).join(' / ')||'—');
    const stopCard=document.getElementById('stop-card');
    const stopped=['FAULT_STOP','PAUSED','ABORTED','COMPLETED'].includes(state);
    stopCard.classList.toggle('fault',state==='FAULT_STOP'||(!activeReason&&lastStop.state==='FAULT_STOP'));
    if (reason) {
      setText('stop-title',(activeReason?(state==='FAULT_STOP'?'Xe đã dừng do lỗi: ':'Lý do dừng: '):'Lần dừng gần nhất: ')+(reasonNames[reason]||reason));
      let detail='';
      if(reason==='straight_wheel_progress_asymmetry') {
        detail='Bản cập nhật đã bỏ điều kiện dừng theo khoảng lệch xung ngắn; mã này chỉ được giữ để giải thích chuyến cũ. Dừng do bánh mất tiến độ thật sự vẫn được chặn bởi giới hạn stall độc lập.';
      } else if(reason==='vision_reacquire_unavailable'||reason==='motion_evidence_lost') {
        detail=`Vision ${evidence.vision_state||'—'}, đường bám ${evidence.path_state||'—'}, độ tin cậy ${Math.round((evidence.vision_confidence||0)*100)}%. Kiểm tra vùng line trong ảnh live.`;
      } else if(reason==='marker_cluster_unconfirmed') {
        detail=`Camera đang thấy ${(evidence.marker_status||marker).visible_bars??0} vạch; cụm marker chưa đủ điều kiện xác nhận. Xem ảnh live và trạng thái marker bên dưới.`;
      } else if(reason==='camera_fault'||reason==='camera_stale') {
        detail=`Khung hình hiện ${evidence.state||'—'}, tuổi ${evidence.frame_age_ms??'—'} ms. Kiểm tra kết nối và quyền truy cập camera Jieli.`;
      } else if(reason==='stale_pwm_frame') {
        detail='ESP32 từ chối frame cũ hơn giới hạn 180 ms, nên PWM vẫn bằng 0. Bản hiện tại bỏ qua frame ngay lúc vừa ARM và chờ frame camera mới trước khi gửi lệnh chạy.';
      } else if(activeReason) detail='Lệnh động cơ đã được đưa về trạng thái dừng. Xem mã lý do và telemetry chi tiết bên dưới.';
      else detail=`Thời điểm: ${lastStop.time||'không lưu'} · quãng đường: ${Number(lastStop.distance_m||0).toFixed(3)} m.`;
      setText('stop-detail',detail||'');
      setText('stop-code','Mã: '+reason+(lastStop.mission_id?' · chuyến '+lastStop.mission_id.slice(0,8):''));
    } else {
      setText('stop-title',state==='NAVIGATING'?'Xe đang chạy theo line':'Xe chưa có lỗi dừng');
      setText('stop-detail',state==='NAVIGATING'?'Theo dõi camera live, marker và encoder ở các thẻ phía trên.':'Chưa có lý do dừng trong chuyến hiện tại.');
      setText('stop-code','');
    }
    const fields={...data};
    document.getElementById('metrics').replaceChildren(...Object.entries(labels).flatMap(([key,label]) => {
      const term = document.createElement('dt'), detail = document.createElement('dd');
      term.textContent = label; detail.textContent = format(fields[key]); return [term, detail];
    }));
    if (document.getElementById('readiness')) {
      const blocker=data.start_blocker;
      setText('readiness',blocker?'Chưa thể chạy: '+blocker:'Interlock đạt. Có thể bắt đầu chuyến.');
      document.getElementById('start').disabled=!!blocker||data.mission_state!=='IDLE';
      const turnBlocker=data.turn_blocker;
      setText('turn-readiness',turnBlocker?'Chưa thể quay đầu: '+turnBlocker:state==='IDLE'?'Có thể quay đầu tại chỗ.':'');
      document.getElementById('turn').disabled=!!turnBlocker||state!=='IDLE';
      if(window.showInspection)showInspection(data);
      const resetBlocker=data.ptz_reset_blocker;
      setText('ptz-reset-readiness',resetBlocker?'Chưa thể khôi phục: '+resetBlocker:'Điều kiện khôi phục PTZ đạt.');
      document.getElementById('reset-ptz').disabled=!!resetBlocker;
    }
  } catch {
    document.getElementById('connection').textContent = 'Mất kết nối với Pi / preview camera';
    setText('camera-state','Mất kết nối'); setText('run-state','Không đọc được trạng thái');
    setText('stop-title','Chưa đọc được lý do dừng'); setText('stop-detail','Kiểm tra kết nối mạng với Pi.');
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
            target = getattr(path, "lookahead", None)
            if target is not None:
                x, y = (round(target.image_xy[0]), round(target.image_xy[1]))
                if 0 <= x < centerline.shape[1] and 0 <= y < centerline.shape[0]:
                    cv2.circle(centerline, (x, y), 12, (255, 0, 255), 2, cv2.LINE_AA)
                    cv2.drawMarker(centerline, (x, y), (0, 255, 255), cv2.MARKER_CROSS, 25, 2, cv2.LINE_AA)
                    cv2.putText(centerline, "LOOKAHEAD LOCK", (max(2, min(x + 14, centerline.shape[1] - 130)), max(16, y - 12)),
                                cv2.FONT_HERSHEY_SIMPLEX, .42, (0, 255, 255), 1, cv2.LINE_AA)
            else:
                cv2.putText(centerline, "LOOKAHEAD UNAVAILABLE", (8, 19), cv2.FONT_HERSHEY_SIMPLEX,
                            .42, (0, 0, 255), 1, cv2.LINE_AA)
            ok, data = cv2.imencode(".jpg", np.hstack((tracking, mask, centerline)))
            self.update({**status, "frame_available": ok}, data.tobytes() if ok else None,
                        clear_image=not ok)
