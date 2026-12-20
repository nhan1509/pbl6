"""Compare line segmentation on actual images without opening a camera."""

import argparse
import csv
import json
import sys
from dataclasses import replace
from math import isfinite
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "edge/src"))
from pbl6_edge.vision.config import RESOLUTIONS, THRESHOLD_MODES, load_config  # noqa: E402


def load_labels(path):
    labels = json.loads(path.read_text(encoding="utf-8")) if path else {}
    if not isinstance(labels, dict):
        raise ValueError("Labels must map filenames to annotation objects")
    for filename, label in labels.items():
        if not isinstance(label, dict):
            raise ValueError(f"Invalid annotation for {filename}")
        center = label.get("center_x")
        present = label.get("line_present")
        if (present is not None and type(present) is not bool
                or center is not None and
                (type(center) not in (int, float) or not isfinite(center)
                 or type(label.get("row")) is not int or present is False)):
            raise ValueError(f"Invalid center or line_present in {filename}")
        bands = label.get("marker_bands_y", [])
        if not isinstance(bands, list) or any(
            not isinstance(band, list) or len(band) != 2 or
            any(type(y) is not int for y in band) or not 0 <= band[0] <= band[1] for band in bands
        ):
            raise ValueError(f"Invalid marker_bands_y in {filename}")
    return labels


def label_result(source, result, label):
    label = label or {}
    width, height = result.resolution
    reference = label.get("center_x")
    if reference is not None and (label["row"] != result.evaluation_y or not 0 <= reference < width):
        raise ValueError(f"Label for {source.name} must use evaluation row {result.evaluation_y}")
    bands = label.get("marker_bands_y", [])
    if any(last >= height for _, last in bands):
        raise ValueError(f"Marker band for {source.name} extends beyond the frame")
    used_rows = result.interpolation_source_rows
    if not used_rows and result.nearest_valid_row is not None:
        used_rows = (result.nearest_valid_row,)
    return {
        "scenario": label.get("scenario"),
        "reference_label_px": reference,
        "absolute_error_px": None if reference is None or result.center_x is None
        else abs(result.center_x - reference),
        "line_present": label.get("line_present"),
        "marker_bands_y": bands,
        "marker_used_as_line": (any(first <= y <= last for first, last in bands for y in used_rows)
                               if bands else None),
    }


def summarize_outcomes(data):
    negatives = [record for record in data if record["line_present"] is False]
    markers = [record for record in data if record["marker_used_as_line"] is not None]
    false_tracking = sum(record["tracking_state"] == "TRACKING" for record in negatives)
    false_valid = sum(record["line_valid"] for record in negatives)
    marker_errors = sum(record["marker_used_as_line"] for record in markers)
    counts = {state: sum(record["tracking_state"] == state for record in data)
              for state in ("TRACKING", "DEGRADED", "LOST")}
    return {
        "state_rates": {state: count / len(data) if data else None for state, count in counts.items()},
        "negative_images": len(negatives),
        "false_tracking": false_tracking, "false_tracking_rate": false_tracking / len(negatives) if negatives else None,
        "false_valid": false_valid, "false_valid_rate": false_valid / len(negatives) if negatives else None,
        "marker_images": len(markers),
        "marker_confusions": marker_errors, "marker_confusion_rate": marker_errors / len(markers) if markers else None,
    }


def analyze(args):
    import cv2
    import numpy as np

    from pbl6_edge.vision.debug import write_images
    from pbl6_edge.vision.metrics import summarize_ms
    from pbl6_edge.vision.pipeline import VisionPipeline

    extensions = {".png", ".jpg", ".jpeg", ".bmp"}
    sources = (sorted(path for path in args.input.iterdir()
                      if path.is_file() and path.suffix.lower() in extensions)
               if args.input.is_dir() else [args.input])
    if not sources:
        raise ValueError("No supported images in input directory")
    labels = load_labels(args.labels)
    args.output.mkdir(parents=True, exist_ok=False)
    modes = THRESHOLD_MODES if args.threshold_mode == "all" else (args.threshold_mode,)
    records, failures = [], []
    for index, source in enumerate(sources, start=1):
        try:
            encoded = np.fromfile(source, dtype=np.uint8)
            image = cv2.imdecode(encoded, cv2.IMREAD_COLOR) if encoded.size else None
        except (OSError, cv2.error):
            image = None
        if image is None or image.shape[1::-1] not in RESOLUTIONS.values():
            failures.append({"image": source.name, "reason": "unreadable_or_unsupported_resolution"})
            continue
        size = image.shape[1::-1]
        settings, calibration = load_config(args.config, size, args.mount)
        group = args.output / f"{index:03d}-{source.stem}"
        group.mkdir()
        for mode in modes:
            # Independent still images must not inherit another image's tracking history.
            pipeline = VisionPipeline(replace(settings, threshold_mode=mode), calibration)
            result, debug = pipeline.process(image)
            write_images(group / mode, debug, result)
            records.append({"image": source.name, "threshold_mode": mode,
                            **label_result(source, result, labels.get(source.name)),
                            **result.as_dict()})
    summary = {}
    for mode in modes:
        data = [r for r in records if r["threshold_mode"] == mode]
        summary[mode] = {
            "images": len(data), "valid": sum(r["line_valid"] for r in data),
            "tracking": sum(r["tracking_state"] == "TRACKING" for r in data),
            "degraded": sum(r["tracking_state"] == "DEGRADED" for r in data),
            "lost": sum(r["tracking_state"] == "LOST" for r in data),
            "wide": sum(r["wide_region_detected"] for r in data),
            "processing_ms": summarize_ms([r["processing_ms"] for r in data]),
            **summarize_outcomes(data),
        }
        for size in RESOLUTIONS.values():
            labeled = [r for r in data if r["reference_label_px"] is not None and r["resolution"] == size]
            errors = [r["absolute_error_px"] for r in labeled if r["absolute_error_px"] is not None]
            key = f"{size[0]}x{size[1]}"
            summary[mode].setdefault("labels_by_resolution", {})[key] = {
                "labeled": len(labeled), "estimated": len(errors),
                "mae_px": round(mean(errors), 3) if errors else None,
            }
    report = {"summary": summary, "skipped": failures, "images": records}
    (args.output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                            encoding="utf-8")
    if args.csv and records:
        fields = [name for name in records[0] if name != "scanline_results"]
        with (args.output / "report.csv").open("x", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows({**record, "tracking_state": record["tracking_state"].value,
                              "resolution": "x".join(map(str, record["resolution"]))} for record in records)
    print(json.dumps({"summary": summary, "skipped": failures}, indent=2, allow_nan=False))
    return 1 if failures or not records else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", required=True, type=Path, metavar="NEW_DIRECTORY")
    parser.add_argument("--threshold-mode", choices=(*THRESHOLD_MODES, "all"), default="all")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--mount")
    parser.add_argument("--labels", type=Path, help="Optional JSON file of reference centers by image")
    parser.add_argument("--csv", action="store_true")
    try:
        return analyze(parser.parse_args(argv))
    except (OSError, RuntimeError, ValueError, TypeError, ImportError) as error:
        print(f"line_analysis_failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
