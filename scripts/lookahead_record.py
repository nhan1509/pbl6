"""Save a bounded window around a lookahead failure without camera-loop I/O."""

from collections import deque
from dataclasses import asdict
import json
from queue import Empty, Full, Queue
from threading import Event, Thread

import cv2

from path_simulate import render
from pbl6_edge.vision.debug import overlay


class LookaheadRecorder:
    context_frames = 2
    event_limit = 8
    byte_limit = 24 * 1024 * 1024

    def __init__(self, root, tracker, logger, *, capture_field_stops=False, only_field_stops=False):
        self.root, self.tracker, self.logger = root, tracker, logger
        self.capture_field_stops = capture_field_stops
        self.only_field_stops = only_field_stops
        self.history = deque(maxlen=self.context_frames)
        self.pending = None
        self.previous_failure = False
        self.events = 0
        self.skipped = 0
        self.written_bytes = 0
        self.queue = Queue(maxsize=2)
        self.stopped = Event()
        self.worker = Thread(target=self._run, daemon=True)

    def __enter__(self):
        self.root.mkdir(parents=True, exist_ok=False)
        self.worker.start()
        return self

    def __exit__(self, *_):
        self._submit()
        self.stopped.set()
        self.worker.join(timeout=3)
        if self.skipped:
            self.logger({"event": "lookahead_capture_skipped", "reason": "writer_busy", "events": self.skipped})
        if self.worker.is_alive():
            self.logger({"event": "lookahead_capture_incomplete", "reason": "writer_timeout"})

    def observe(self, status, vision, debug, path):
        failed = (not self.only_field_stops and path.command.stop_reason == "lookahead_unavailable") or (
            self.capture_field_stops and status.get("field_stop_triggered", False))
        frame = (status, vision, debug, path)
        if self.pending is not None:
            trigger, frames = self.pending
            frames.append(("after", frame))
            if len(frames) >= trigger + 1 + self.context_frames:
                self._submit()
        if failed and not self.previous_failure and self.pending is None and self.events < self.event_limit:
            frames = [("before", entry) for entry in self.history]
            self.pending = (len(frames), [*frames, ("stop", frame)])
            self.events += 1
        self.previous_failure = failed
        self.history.append(frame)

    def _submit(self):
        if self.pending is not None:
            try:
                self.queue.put_nowait(self.pending)
            except Full:
                self.skipped += 1
            self.pending = None

    def _run(self):
        while not self.stopped.is_set() or not self.queue.empty():
            try:
                trigger, frames = self.queue.get(timeout=.1)
            except Empty:
                continue
            frame_id = frames[trigger][1][1].frame_id
            try:
                self._save(frame_id, frames)
            except (OSError, ValueError, cv2.error) as error:
                self.logger({"event": "lookahead_capture_failed", "frame_id": frame_id, "reason": str(error)})

    def _save(self, frame_id, frames):
        files = {}
        metadata = []
        for role, (status, vision, debug, path) in frames:
            metadata.append({"role": role, "status": status, "vision": asdict(vision), "path": asdict(path),
                             "lookahead_recovered": role == "after" and path.lookahead is not None})
            if debug is None:
                continue
            name = f"{vision.frame_id:08d}"
            images = (("original", debug.original), ("mask", debug.binary_clean),
                      ("scanlines", overlay(debug, vision)),
                      ("path", render(debug.original, vision, self.tracker, path)[:vision.resolution[1]]))
            for label, image in images:
                ok, data = cv2.imencode(".png", image)
                if not ok:
                    raise OSError(f"Cannot encode {label} for frame {vision.frame_id}")
                directory = "originals" if label == "original" else "diagnostics"
                files[f"{directory}/{name}-{label}.png"] = data.tobytes()
        files["metadata.json"] = json.dumps({"stop_frame_id": frame_id, "frames": metadata},
                                            allow_nan=False, indent=2).encode("utf-8")
        size = sum(map(len, files.values()))
        if self.written_bytes + size > self.byte_limit:
            self.logger({"event": "lookahead_capture_skipped", "frame_id": frame_id, "reason": "byte_limit"})
            return
        self.written_bytes += size
        directory = self.root / f"stop-{frame_id:08d}"
        directory.mkdir()
        for subdir in ("originals", "diagnostics"):
            (directory / subdir).mkdir()
        for name, content in files.items():
            (directory / name).write_bytes(content)
        self.logger({"event": "lookahead_capture_saved", "frame_id": frame_id, "directory": str(directory)})
