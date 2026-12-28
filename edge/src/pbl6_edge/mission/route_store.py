"""Persist inspected routes and analyze each station photo while the car is stopped."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
from threading import RLock

ROUTE_ID = re.compile(r'[0-9]{8}-[0-9]{6}-[0-9a-f]{8}')
IMAGE_NAME = re.compile(r'S[0-9]{2,3}-PAN_[0-9]{3}\.jpg')
RUNNING, INTERRUPTED = 'RUNNING', 'INTERRUPTED'
PENDING, DONE, ERROR = 'PENDING', 'DONE', 'ERROR'


def disease_name(label):
    """English class name from the model, readable on the page."""
    return ' '.join(label.replace('_', ' ').split())


def annotate(image, detections):
    import cv2
    canvas = image.copy()
    height, width = canvas.shape[:2]
    for item in reversed(detections):
        left, top, right, bottom = (int(round(value)) for value in item['xyxy'])
        color = (80, 180, 60) if 'healthy' in item['nhan'].lower() else (40, 60, 230)
        cv2.rectangle(canvas, (left, top), (right, bottom), color, 2)
        text = disease_name(item['nhan'])
        (text_w, text_h), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, .55, 1)
        x = max(0, min(left, width-text_w-6))
        y = min(height-base-3, max(text_h+6, top))
        cv2.rectangle(canvas, (x, y-text_h-6), (x+text_w+6, y+base), color, -1)
        cv2.putText(canvas, text, (x+3, y-3), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1, cv2.LINE_AA)
    return canvas


class RouteStore:
    """One folder per run. A route exists only once its first photo is saved."""
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.route = None
        self.mission_id = None
        self.started = None
        self.closed = False
        for data in self._all():
            if data['status'] == RUNNING:
                data['status'] = INTERRUPTED
                self._write(data)

    def _write(self, data):
        data['updated'] = datetime.now().astimezone().isoformat(timespec='milliseconds')
        path = self.root/data['id']/'route.json'
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding='utf-8')
        temporary.replace(path)

    def _read(self, route_id):
        if not isinstance(route_id, str) or not ROUTE_ID.fullmatch(route_id):
            return None
        try:
            data = json.loads((self.root/route_id/'route.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get('id') == route_id else None

    def _all(self):
        folders = sorted((p.name for p in self.root.iterdir() if p.is_dir()), reverse=True)
        return [data for data in map(self._read, folders) if data is not None]

    def begin(self, mission_id, started=None):
        with self.lock:
            self.mission_id = mission_id
            self.started = started or datetime.now().astimezone()

    def add_image(self, item):
        """Move one saved station PNG into the route and return (key, path)."""
        with self.lock:
            if self.route is None:
                started = self.started or datetime.now().astimezone()
                mission_id = self.mission_id or '0'*8
                self.route = dict(id=f'{started:%Y%m%d-%H%M%S}-{mission_id[:8]}', mission_id=mission_id,
                                  started_at=started.isoformat(timespec='seconds'), ended_at=None,
                                  status=RUNNING, reason=None, images={})
                (self.root/self.route['id']).mkdir()
            key = f"{item['station']}-{item['preset']}"
            source = Path(item['path'])
            target = self.root/self.route['id']/(key+'.png')
            shutil.move(str(source), str(target))
            target.with_suffix('.jpg').unlink(missing_ok=True)
            self.route['images'][key] = dict(station=item['station'], preset=item['preset'], state=PENDING,
                                             captured_at=item.get('captured_at_unix'), detections=[],
                                             inference_ms=None, error=None, simulated=False, model=None)
            self._write(self.route)
            return key, target

    def image_path(self, key):
        with self.lock:
            return self.root/self.route['id']/(key+'.png')

    def pending(self):
        with self.lock:
            return [] if self.route is None else [k for k, v in self.route['images'].items() if v['state'] != DONE]

    def save_result(self, key, image, detections, inference_ms, *, model=None, simulated=False):
        import cv2
        ok, encoded = cv2.imencode('.jpg', annotate(image, detections), [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise OSError('Cannot encode annotated image')
        with self.lock:
            self.image_path(key).with_suffix('.jpg').write_bytes(encoded.tobytes())
            self.route['images'][key].update(state=DONE, detections=detections, inference_ms=round(inference_ms, 1),
                                             error=None, simulated=simulated, model=model)
            self._write(self.route)

    def save_error(self, key, reason, *, final=False):
        with self.lock:
            self.route['images'][key].update(state=ERROR if final else PENDING, error=reason)
            self._write(self.route)

    def finish(self, status, reason):
        with self.lock:
            self.closed = True
            if self.route is not None:
                self.route.update(status=status, reason=reason,
                                  ended_at=datetime.now().astimezone().isoformat(timespec='seconds'))
                self._write(self.route)

    def listing(self):
        with self.lock:
            return [dict(id=d['id'], started_at=d['started_at'], status=d['status'], reason=d.get('reason'),
                         updated=d['updated'], images=len(d['images']),
                         stations=len({v['station'] for v in d['images'].values()})) for d in self._all()]

    def detail(self, route_id):
        with self.lock:
            data = self._read(route_id)
            if data is None:
                return None
            stations = {}
            for key, value in data['images'].items():
                names = list(dict.fromkeys(disease_name(d['nhan']) for d in value['detections']))
                stations.setdefault(value['station'], []).append(dict(
                    pan=int(value['preset'][4:]), state=value['state'], names=names, simulated=value['simulated'],
                    image=key+'.jpg' if value['state'] == DONE else None))
            return dict(id=data['id'], updated=data['updated'],
                        stations=[dict(station=name, images=sorted(images, key=lambda v: v['pan']))
                                  for name, images in sorted(stations.items())])

    def jpeg(self, route_id, name):
        with self.lock:
            if self._read(route_id) is None or not IMAGE_NAME.fullmatch(name):
                return None
            try:
                return (self.root/route_id/name).read_bytes()
            except OSError:
                return None

    def delete(self, route_id):
        """Return an operator message on refusal, otherwise None after deletion."""
        with self.lock:
            if self._read(route_id) is None:
                return 'Không tìm thấy tuyến này.'
            if self.route is not None and self.route['id'] == route_id:
                return 'Tuyến đang chạy hoặc vừa kết thúc. Thử lại sau vài giây.'
            shutil.rmtree(self.root/route_id)
            return None

    def web_get(self, path):
        """Read-only routes for the Pi page: (content type, body) or None."""
        if path == '/routes.json':
            return 'application/json', json.dumps(self.listing()).encode()
        parts = path.split('/')
        if len(parts) == 3 and parts[1] == 'routes' and parts[2].endswith('.json'):
            data = self.detail(parts[2][:-5])
            return None if data is None else ('application/json', json.dumps(data).encode())
        if len(parts) == 4 and parts[1] == 'routes':
            data = self.jpeg(parts[2], parts[3])
            return None if data is None else ('image/jpeg', data)
        return None


class StationAnalyzer:
    """Analyze on one worker. A slow or failed image never stops the route."""
    def __init__(self, store, load_detector, emit, *, wait_s=4., simulated=False):
        self.store, self.load_detector, self.emit = store, load_detector, emit
        self.wait_s, self.simulated = wait_s, simulated
        self.detector = None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='leaf-analysis')
        if not simulated:
            # Load before the first station so that loading time is not spent there.
            self.pool.submit(self._warm_up)

    def _load(self):
        if self.detector is None:
            self.detector = self.load_detector()
        return self.detector

    def _warm_up(self):
        try:
            self._load()
            self.emit(dict(event='leaf_model_ready'))
        except Exception as error:
            self.emit(dict(event='leaf_model_failed', reason=type(error).__name__))

    def _analyze(self, key, final=False):
        try:
            import cv2
            image = cv2.imread(str(self.store.image_path(key)), cv2.IMREAD_COLOR)
            if image is None:
                raise OSError('Cannot decode station image')
            detector = None if self.simulated else self._load()
            detections, elapsed = ([], 0.) if detector is None else detector.infer(image)
            self.store.save_result(key, image, detections, elapsed, simulated=self.simulated,
                                   model=None if detector is None else detector.path.name)
            self.emit(dict(event='leaf_image_mocked' if self.simulated else 'leaf_image_inferred', image=key,
                           inference_ms=round(elapsed, 1), detections=len(detections)))
        except Exception as error:
            reason = type(error).__name__
            self.emit(dict(event='leaf_image_inference_failed', image=key, reason=reason, final=final))
            try:
                self.store.save_error(key, reason, final=final)
            except OSError:
                pass

    def __call__(self, item):
        key, path = self.store.add_image(item)
        try:
            self.pool.submit(self._analyze, key).result(timeout=self.wait_s)
        except FutureTimeout:
            self.emit(dict(event='leaf_image_deferred', image=key, waited_s=self.wait_s))
        return path

    def retry_pending(self, timeout_s=30.):
        """Once the run has ended, analyze every photo that has no result yet."""
        def retry():
            for key in self.store.pending():
                self._analyze(key, final=True)
        try:
            self.pool.submit(retry).result(timeout=timeout_s)
        except FutureTimeout:
            self.emit(dict(event='leaf_retry_timeout', timeout_s=timeout_s))

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
