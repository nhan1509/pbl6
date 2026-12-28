"""Read-only LAN preview for the camera validation tool."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Condition, Lock, Thread
from time import monotonic

PAGE = """<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PBL6 · Kiểm thử camera</title>
<style>
body { margin: 2rem auto; padding: 0 1rem; max-width: 720px;
       background: #151719; color: #f5f5f5; font: 1rem system-ui; }
h1 { font-size: 1.5rem; }
#status { min-height: 3rem; line-height: 1.5; }
figure { position: relative; margin: 0; background: #242729; aspect-ratio: 4 / 3; }
img { width: 100%; height: 100%; display: block; }
figure::before, figure::after { content: ''; position: absolute; pointer-events: none;
    top: 50%; left: 50%; transform: translate(-50%, -50%); background: #62ff98;
    box-shadow: 0 0 2px #000; }
figure::before { width: 28px; height: 2px; }
figure::after { width: 2px; height: 28px; }
</style>
<h1>Kiểm thử camera</h1>
<p id="status" role="status">Đang kết nối…</p>
<figure><img id="preview" alt="Luồng hình ảnh camera" src="/stream.mjpg"></figure>
<script>
const status = document.querySelector('#status');
const preview = document.querySelector('#preview');
async function refresh() {
  try {
    const response = await fetch('/status.json', {
      cache: 'no-store', signal: AbortSignal.timeout(2000)
    });
    if (!response.ok) throw Error();
    const s = await response.json();
    const state = {starting: 'Đang khởi tạo', warming_up: 'Đang ổn định ảnh',
                   streaming: 'Camera đang chạy', stalled: 'Khung hình gián đoạn'}[s.state];
    status.textContent = state + ' · ' + s.model + ' · ' + s.width + '×' + s.height +
      ' · Tâm (' + s.center.join(', ') + ') · ' + (s.fps ?? '…') + ' / ' +
      s.target_fps + ' FPS · Focus ' + (s.lens_dioptres ?? '…') + ' D';
    preview.style.visibility = s.state === 'stalled' ? 'hidden' : 'visible';
  } catch {
    status.textContent = 'Mất kết nối với công cụ camera';
    preview.style.visibility = 'hidden';
  }
  setTimeout(refresh, 1000);
}
refresh();
</script>
</html>""".encode()


class Preview:
    def __init__(self, **status):
        self._changed = Condition()
        self._status = status
        self._sequence = 0
        self._jpeg = None
        self._updated = None
        self._snapshot = None

    def update(self, status, jpeg=None, *, clear_image=False, snapshot=None):
        with self._changed:
            self._status.update(status)
            if status.get("state") == "streaming":
                self._updated = monotonic()
            if clear_image:
                self._jpeg = None
                self._snapshot = None
            if jpeg is not None:
                self._updated = monotonic()
                self._jpeg = jpeg
                self._snapshot = (self._updated, snapshot) if snapshot is not None else None
                self._sequence += 1
                self._changed.notify_all()

    def status(self):
        with self._changed:
            latest = self._status.copy()
            if latest.get("state") == "streaming" and self._updated is not None and monotonic() - self._updated > 2:
                latest.update(state="stalled", fps=None)
                if "vision" in latest:
                    latest.update(vision=None, frame_available=False, preview_frame_id=None)
            if "snapshot_available" in latest:
                latest["snapshot_available"] = self._fresh_snapshot() is not None
            return latest

    def _fresh_snapshot(self):
        if self._snapshot is None or self._status.get("state") != "streaming":
            return None
        captured_at, snapshot = self._snapshot
        return snapshot if monotonic() - captured_at <= 2 else None

    def snapshot(self):
        with self._changed:
            return self._fresh_snapshot()

    def next_image(self, sequence):
        with self._changed:
            ready = self._changed.wait_for(lambda: self._sequence != sequence, timeout=1)
            if not ready:
                return sequence, None
            fresh = self._updated is not None and monotonic() - self._updated <= 2
            return self._sequence, self._jpeg if fresh else None


@contextmanager
def serve(host, port, preview, page=PAGE, *, snapshot_encoder=None, command_handler=None, get_handler=None):
    snapshot_lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            # Camera metrics are logged by the capture loop.
            pass

        def respond(self, content_type, body=None, *, status=200, frame_id=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            if frame_id is not None:
                self.send_header("X-Frame-Id", str(frame_id))
                self.send_header("Content-Disposition", f'attachment; filename="line-frame-{frame_id}.png"')
            if body is not None:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body is not None:
                self.wfile.write(body)

        def send_snapshot(self):
            if not snapshot_lock.acquire(blocking=False):
                self.respond("text/plain; charset=utf-8", b"Snapshot busy", status=429)
                return
            try:
                snapshot = preview.snapshot()
                if snapshot is None:
                    self.respond("text/plain; charset=utf-8", b"No fresh camera frame", status=503)
                    return
                frame_id, image = snapshot
                try:
                    encoded = snapshot_encoder(image)
                except (OSError, ValueError, RuntimeError):
                    self.respond("text/plain; charset=utf-8", b"Could not encode PNG", status=500)
                    return
                self.respond("image/png", encoded, frame_id=frame_id)
            finally:
                snapshot_lock.release()

        def do_GET(self):
            try:
                if self.path == "/":
                    self.respond("text/html; charset=utf-8", page)
                elif self.path == "/status.json":
                    self.respond("application/json", json.dumps(preview.status(), allow_nan=False).encode())
                elif self.path == "/snapshot.png" and snapshot_encoder is not None:
                    self.send_snapshot()
                elif self.path == "/stream.mjpg":
                    self.respond("multipart/x-mixed-replace; boundary=frame")
                    sequence = 0
                    while not shutdown:
                        sequence, jpeg = preview.next_image(sequence)
                        if jpeg is not None:
                            self.wfile.write(
                                b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n"
                            )
                else:
                    found = get_handler(self.path.partition('?')[0]) if get_handler is not None else None
                    if found is None:
                        self.send_error(404)
                    else:
                        self.respond(*found)
            except (ConnectionError, TimeoutError):
                pass

        def do_POST(self):
            if command_handler is None or self.path != '/mission/command':
                self.send_error(404)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 256:
                    self.close_connection = True
                    self.send_error(400)
                    return
                body = json.loads(self.rfile.read(length))
                status, response = command_handler(self.headers.get('X-Mission-Token', ''), body)
                self.respond('application/json', json.dumps(response).encode(), status=status)
            except (ValueError, TypeError, ConnectionError, TimeoutError):
                self.close_connection = True
                self.send_error(400)

    shutdown = False
    with ThreadingHTTPServer((host, port), Handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            shutdown = True
            server.shutdown()
            worker.join()
