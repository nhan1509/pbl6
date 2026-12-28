"""CPU inference adapter for the exported end-to-end YOLO26n ONNX model."""
from __future__ import annotations

import ast
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import onnxruntime as ort


class LeafDiseaseDetector:
    def __init__(self, model_path, confidence=0.25):
        self.path = Path(model_path)
        if not self.path.is_file():
            raise FileNotFoundError(f"Leaf model not found: {self.path}")
        if not 0.0 < confidence < 1.0:
            raise ValueError("confidence must be between 0 and 1")
        self.confidence = float(confidence)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(self.path), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        inputs = self.session.get_inputs()
        outputs = self.session.get_outputs()
        if len(inputs) != 1 or inputs[0].shape not in ([1, 3, 640, 640], [1, 3, 256, 256]) or len(outputs) != 1:
            raise ValueError("Expected a 640 or 256 square input and one end-to-end detection output")
        self.size = inputs[0].shape[-1]
        self.input_name = inputs[0].name
        metadata = self.session.get_modelmeta().custom_metadata_map
        self.version = metadata.get("version", "unknown")
        try:
            names = ast.literal_eval(metadata["names"])
            self.names = {int(key): str(value) for key, value in names.items()}
        except (KeyError, ValueError, SyntaxError, AttributeError, TypeError) as exc:
            raise ValueError("Model metadata does not contain a valid class map") from exc
        if len(self.names) != 10:
            raise ValueError("Expected the model's 10 tomato disease/healthy classes")

    def _letterbox(self, image):
        height, width = image.shape[:2]
        scale = self.size / max(width, height)
        resized_w, resized_h = int(round(width * scale)), int(round(height * scale))
        resized = cv2.resize(image, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
        left = (self.size - resized_w) // 2
        top = (self.size - resized_h) // 2
        canvas = np.full((self.size, self.size, 3), 114, dtype=np.uint8)
        canvas[top:top + resized_h, left:left + resized_w] = resized
        tensor = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        return tensor, scale, left, top

    def infer(self, image_bgr):
        if not isinstance(image_bgr, np.ndarray) or image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
            raise ValueError("Expected a BGR image")
        height, width = image_bgr.shape[:2]
        tensor, scale, pad_x, pad_y = self._letterbox(image_bgr)
        started = perf_counter()
        output = self.session.run(None, {self.input_name: tensor})[0]
        elapsed_ms = (perf_counter() - started) * 1000.0
        rows = np.asarray(output)
        if rows.ndim == 3 and rows.shape[0] == 1:
            rows = rows[0]
        if rows.ndim != 2 or rows.shape[1] != 6:
            raise ValueError(f"Unexpected end-to-end model output shape: {output.shape}")
        objects = []
        for x1, y1, x2, y2, score, class_id in rows:
            if not np.isfinite([x1, y1, x2, y2, score, class_id]).all() or score < self.confidence:
                continue
            class_index = int(class_id)
            if abs(class_id - class_index) > 1e-3 or class_index not in self.names:
                continue
            box = [
                float(np.clip((x1 - pad_x) / scale, 0, width)),
                float(np.clip((y1 - pad_y) / scale, 0, height)),
                float(np.clip((x2 - pad_x) / scale, 0, width)),
                float(np.clip((y2 - pad_y) / scale, 0, height)),
            ]
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            objects.append({"nhan": self.names[class_index], "tin_cay": float(score), "xyxy": box})
        objects.sort(key=lambda item: item["tin_cay"], reverse=True)
        return objects, elapsed_ms

    def infer_path(self, path):
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            raise OSError("Cannot decode station image")
        objects, elapsed_ms = self.infer(image)
        return objects, elapsed_ms
