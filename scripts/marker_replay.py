"""Offline validation of START/STATION/END using a locked corner_capture recording."""
import argparse
import json
from math import pi
from pathlib import Path
import sys

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"edge/src"))
from pbl6_edge.camera.usb_profile import load_usb_profile
from pbl6_edge.vision.marker_validation import load_marker_config, observe_bars, MarkerSequence


def replay(recording, profile, cfg):
    summary = json.loads((recording/"summary.json").read_text(encoding="utf-8"))
    if not summary.get("capture_only") or summary.get("motion_ever_armed_or_nonzero"):
        raise ValueError("Expected a capture-only recording with no motor output")
    if tuple(summary["resolution"]) != tuple(profile["resolution"]):
        raise ValueError("Recording resolution does not match calibrated camera")
    sx,sy = profile["meters_per_pixel_x"],profile["meters_per_pixel_y"]
    mpp = pi*summary["wheel_diameter_m"]/summary["pulses_per_turn"]
    sequence = MarkerSequence(cfg)
    baseline = None
    previous = None
    accepted,skipped = 0,0
    speed_unready_frames = 0
    events = []
    with (recording/"records.jsonl").open(encoding="utf-8") as records:
        for line in records:
            row = json.loads(line)
            encoder = row.get("encoder") or {}
            age = row.get("encoder_age_ms")
            counts = (encoder.get("left_count"),encoder.get("right_count"))
            if (age is None or age > cfg["max_encoder_age_ms"] or
                    not all(type(c) is int and c >= 0 for c in counts)):
                skipped += 1
                sequence.reset()
                continue
            if previous is not None and any(a < b for a,b in zip(counts,previous)):
                raise ValueError("Encoder count regressed during recording")
            previous = counts
            # Firmware vl/vr mark speed-estimate validity, not raw count validity.
            if not encoder.get('left_valid') or not encoder.get('right_valid'):
                speed_unready_frames += 1
            if baseline is None:
                baseline = counts
            delta = tuple(a-b for a,b in zip(counts,baseline))
            if abs(delta[0]-delta[1])*mpp/summary["wheelbase_m"] > .35:
                raise ValueError("Recording is not a straight forward pass; repeat without lifting or turning")
            img = cv2.imread(str(recording/row["image"]))
            if img is None:
                skipped += 1
                sequence.reset()
                continue
            observation = observe_bars(img,sx,sy,cfg)
            accepted += 1
            event = sequence.update(row["frame_id"],sum(delta)*mpp/2,observation,img.shape[0],sy)
            if event:
                event["frame_id"] = row["frame_id"]
                events.append(event)
                print("----\n"+json.dumps(event,allow_nan=False),flush=True)
    if sequence.pending:
        sequence.reset()
    return {"event":"marker_replay_complete","frames":accepted,"skipped":skipped,
            "speed_unready_frames":speed_unready_frames,"rejected_clusters":sequence.rejected,"markers":events}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recording",required=True,type=Path)
    parser.add_argument("--usb-profile",type=Path,default=ROOT/"edge/config/usb_webcam_measured_130mm.json")
    parser.add_argument("--config",type=Path,default=ROOT/"edge/config/marker_validation.json")
    args = parser.parse_args()
    report = replay(args.recording,load_usb_profile(args.usb_profile),load_marker_config(args.config))
    print("----\n"+json.dumps(report,allow_nan=False),flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
