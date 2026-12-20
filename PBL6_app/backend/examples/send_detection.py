"""Run on the Pi after AI has produced its result. Requires httpx."""

import argparse
import json
import mimetypes
import os
from pathlib import Path

import httpx

parser = argparse.ArgumentParser()
parser.add_argument("--url", required=True, help="Backend base URL")
parser.add_argument("--vehicle-id", required=True)
parser.add_argument(
    "--message-id", required=True, help="Persist this UUID and reuse it on retries"
)
parser.add_argument("--image", required=True, type=Path)
parser.add_argument("--disease", required=True)
parser.add_argument(
    "--captured-at", required=True, help="ISO-8601 timestamp with timezone"
)
parser.add_argument("--confidence", type=float)
args = parser.parse_args()
key = os.environ.get("PBL6_DEVICE_KEY")
if not key:
    parser.error("Set PBL6_DEVICE_KEY with the key provisioned for this Pi.")
metadata = {
    "message_id": args.message_id,
    "disease_name": args.disease,
    "confidence": args.confidence,
    "captured_at": args.captured_at,
}
with args.image.open("rb") as image:
    response = httpx.post(
        f"{args.url.rstrip('/')}/api/v1/vehicles/{args.vehicle_id}/ai-detections",
        headers={"Authorization": f"Bearer {key}"},
        data={"metadata": json.dumps(metadata)},
        files={
            "image": (
                args.image.name,
                image,
                mimetypes.guess_type(args.image.name)[0] or "application/octet-stream",
            )
        },
        timeout=30,
    )
response.raise_for_status()
print(response.text)
