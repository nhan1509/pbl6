"""Exercise the Dart API client against real HTTP and PostgreSQL with isolated test data."""

import io
import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import httpx
from PIL import Image
from sqlalchemy import delete, select

from app.config import settings
from app.db import SessionLocal
from app.models import (
    Detection,
    Device,
    RefreshSession,
    User,
    Vehicle,
    VehicleUser,
    now,
)
from app.security import digest, passwords


def main():
    root = Path(__file__).resolve().parents[2]
    config_path = root / "build" / "test-backend-config.json"
    user_id, vehicle_id, device_id = uuid4(), uuid4(), uuid4()
    password, key = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    email = f"integration-{user_id}@test.local"
    try:
        with SessionLocal() as db:
            db.add(
                User(
                    id=user_id,
                    email=email,
                    password_hash=passwords.hash(password),
                    role="VIEWER",
                )
            )
            db.add(
                Vehicle(
                    id=vehicle_id,
                    code=f"IT-{str(vehicle_id)[:8]}",
                    name="INTEGRATION TEST",
                )
            )
            db.flush()
            db.add(
                Device(
                    id=device_id,
                    vehicle_id=vehicle_id,
                    name="INTEGRATION TEST",
                    key_hash=digest(key),
                )
            )
            db.add(
                VehicleUser(vehicle_id=vehicle_id, user_id=user_id, permission="VIEWER")
            )
            db.commit()
        image = io.BytesIO()
        Image.new("RGB", (30, 30), "green").save(image, "JPEG")
        for confidence in (0.91, None):
            response = httpx.post(
                f"http://127.0.0.1:8000/api/v1/vehicles/{vehicle_id}/ai-detections",
                headers={"Authorization": f"Bearer {key}"},
                data={
                    "metadata": json.dumps(
                        {
                            "message_id": str(uuid4()),
                            "disease_name": "INTEGRATION TEST leaf",
                            "confidence": confidence,
                            "captured_at": now().isoformat(),
                        }
                    )
                },
                files={"image": ("test.jpg", image.getvalue(), "image/jpeg")},
                timeout=15,
            )
            response.raise_for_status()
        config_path.write_text(
            json.dumps(
                {
                    "email": email,
                    "password": password,
                    "vehicle_id": str(vehicle_id),
                }
            ),
            encoding="utf-8",
        )
        environment = os.environ.copy()
        environment["PBL6_INTEGRATION_CONFIG"] = str(config_path)
        flutter = shutil.which("flutter")
        if not flutter:
            raise RuntimeError("Flutter is not on PATH")
        result = subprocess.run(
            [
                flutter,
                "--suppress-analytics",
                "test",
                "--no-pub",
                "test/live_backend_test.dart",
            ],
            cwd=root,
            env=environment,
            check=False,
        )
        if result.returncode:
            raise RuntimeError("Live Dart/backend integration test failed")
    finally:
        config_path.unlink(missing_ok=True)
        with SessionLocal() as db:
            images = list(
                db.scalars(
                    select(Detection.image_name).where(
                        Detection.vehicle_id == vehicle_id
                    )
                )
            )
            from app.models import InferenceRun, AIObject, Camera
            runs = select(InferenceRun.id).join(Detection, Detection.id==InferenceRun.media_id).where(Detection.vehicle_id==vehicle_id)
            db.execute(delete(AIObject).where(AIObject.inference_id.in_(runs)))
            db.execute(delete(InferenceRun).where(InferenceRun.id.in_(runs)))
            db.execute(delete(Detection).where(Detection.vehicle_id == vehicle_id))
            db.execute(delete(Camera).where(Camera.vehicle_id==vehicle_id))
            db.execute(delete(Device).where(Device.id == device_id))
            db.execute(delete(VehicleUser).where(VehicleUser.user_id == user_id))
            db.execute(delete(RefreshSession).where(RefreshSession.user_id == user_id))
            db.execute(delete(Vehicle).where(Vehicle.id == vehicle_id))
            db.execute(delete(User).where(User.id == user_id))
            db.commit()
        for name in images:
            (settings.media_root / name).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
