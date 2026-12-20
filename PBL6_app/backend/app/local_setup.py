"""Idempotent local setup for the single-command developer launcher."""

import json
import secrets
import sys

from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .models import Device, User, Vehicle
from .security import digest, passwords


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with SessionLocal() as db:
        email = settings.admin_email.strip().lower()
        if not db.scalar(select(User).where(User.email == email)):
            db.add(
                User(
                    email=email,
                    password_hash=passwords.hash(settings.admin_password),
                    role="ADMIN",
                )
            )
        vehicle = db.scalar(select(Vehicle).order_by(Vehicle.created_at).limit(1))
        if vehicle is None:
            vehicle = Vehicle(code="PBL6-01", name="Xe PBL6")
            db.add(vehicle)
            db.flush()
        settings.media_root.mkdir(parents=True, exist_ok=True)
        connection_file = settings.media_root / "pi-connection.json"
        device = None
        if connection_file.exists():
            connection = json.loads(connection_file.read_text(encoding="utf-8"))
            device = db.scalar(
                select(Device).where(
                    Device.key_hash == digest(connection["api_key"]),
                    Device.active.is_(True),
                )
            )
        if device is None:
            key = secrets.token_urlsafe(48)
            device = Device(
                vehicle_id=vehicle.id, name="Raspberry Pi 4", key_hash=digest(key)
            )
            db.add(device)
            db.flush()
            # Write before commit; the next run validates credentials against
            # the database and replaces them if this transaction failed.
            connection_file.write_text(
                json.dumps(
                    {
                        "vehicle_id": str(vehicle.id),
                        "device_id": str(device.id),
                        "api_key": key,
                        "backend_url": "SET_TO_YOUR_BACKEND_URL",
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        db.commit()
        print(
            "Local account and vehicle are ready. Pi credentials are in backend/storage/pi-connection.json."
        )


if __name__ == "__main__":
    main()
