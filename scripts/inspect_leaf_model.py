"""Inspect and smoke-test the deployed leaf ONNX artifact on Raspberry Pi."""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "edge/src"))
from pbl6_edge.vision.leaf_disease import LeafDiseaseDetector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, nargs="?",
                        default=ROOT / "edge/models/A00_int8_640.onnx")
    parser.add_argument("--image", type=Path, help="Run inference on an image saved on disk")
    parser.add_argument("--mock-healthy", action="store_true",
                        help="With --image, return a labeled healthy mock without running inference")
    args = parser.parse_args()
    if args.mock_healthy and args.image is None:
        parser.error("--mock-healthy requires --image")
    if args.image is not None:
        if not args.image.is_file():
            parser.error(f"Image not found: {args.image}")
        if args.mock_healthy:
            result = dict(mo_phong=True, mock_label="healthy", ket_luan="Lá khỏe", doi_tuong=[])
        else:
            detector = LeafDiseaseDetector(args.model)
            boxes, elapsed_ms = detector.infer_path(args.image)
            result = dict(mo_phong=False, doi_tuong=boxes, inference_ms=elapsed_ms)
        print(json.dumps(dict(image=str(args.image), **result), ensure_ascii=False))
        return
    session = ort.InferenceSession(str(args.model), providers=["CPUExecutionProvider"])
    meta = session.get_modelmeta()
    print(json.dumps({
        "runtime": ort.__version__,
        "providers": session.get_providers(),
        "metadata": meta.custom_metadata_map,
        "inputs": [{"name": x.name, "shape": x.shape, "type": x.type} for x in session.get_inputs()],
        "outputs": [{"name": x.name, "shape": x.shape, "type": x.type} for x in session.get_outputs()],
    }, ensure_ascii=False))
    input_meta = session.get_inputs()[0]
    shape = [1 if not isinstance(v, int) else v for v in input_meta.shape]
    sample = np.zeros(shape, dtype=np.float32)
    session.run(None, {input_meta.name: sample})
    times = []
    for _ in range(3):
        start = time.perf_counter()
        outputs = session.run(None, {input_meta.name: sample})
        times.append((time.perf_counter() - start) * 1000)
    print(json.dumps({"smoke_output_shapes": [list(value.shape) for value in outputs],
                      "inference_ms": times, "inference_mean_ms": sum(times) / len(times)}))
    detector = LeafDiseaseDetector(args.model)
    boxes, elapsed_ms = detector.infer(np.zeros((480, 640, 3), dtype=np.uint8))
    print(json.dumps({"decoder_smoke": True, "class_count": len(detector.names),
                      "confidence_threshold": detector.confidence,
                      "decoded_detections_on_blank": len(boxes),
                      "decode_inference_ms": elapsed_ms}))


if __name__ == "__main__":
    main()
