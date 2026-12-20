import io
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import engine, get_db
from app.main import app
from app.models import Detection, Device, User, Vehicle, VehicleUser, now
from app.security import digest, passwords


@pytest.fixture()
def api(tmp_path, monkeypatch):
    # Real PostgreSQL transaction. Every test rolls its data back, including
    # commits performed inside request handlers.
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    monkeypatch.setattr(settings, "media_root", tmp_path)
    password = "Test-only-password-123"
    admin = User(
        email=f"{uuid4()}@test.local",
        password_hash=passwords.hash(password),
        role="ADMIN",
    )
    viewer = User(
        email=f"{uuid4()}@test.local",
        password_hash=passwords.hash(password),
        role="VIEWER",
    )
    vehicle = Vehicle(code=str(uuid4()), name="Test vehicle")
    other = Vehicle(code=str(uuid4()), name="Other vehicle")
    db.add_all([admin, viewer, vehicle, other])
    db.flush()
    device = Device(
        vehicle_id=vehicle.id, name="Pi test", key_hash=digest("test-device-key")
    )
    db.add_all(
        [
            device,
            VehicleUser(vehicle_id=vehicle.id, user_id=viewer.id, permission="VIEWER"),
        ]
    )
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as client:
        yield client, db, admin, viewer, vehicle, other, device, password
    app.dependency_overrides.clear()
    db.close()
    transaction.rollback()
    connection.close()


def login(client, user, password):
    response = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": password}
    )
    assert response.status_code == 200
    return response.json()


def headers(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def image_bytes():
    output = io.BytesIO()
    Image.new("RGB", (20, 20), "green").save(output, format="JPEG")
    return output.getvalue()


def upload(
    client, vehicle, message=None, disease="Bệnh đốm lá", image=None, confidence=0.95
):
    metadata = {
        "message_id": message or str(uuid4()),
        "disease_name": disease,
        "captured_at": "2026-11-23T08:00:00Z",
        "confidence": confidence,
    }
    return client.post(
        f"/api/v1/vehicles/{vehicle.id}/ai-detections",
        headers={"Authorization": "Bearer test-device-key"},
        data={"metadata": json.dumps(metadata)},
        files={
            "image": (
                "leaf.jpg",
                image if image is not None else image_bytes(),
                "image/jpeg",
            )
        },
    )


def test_auth_refresh_reuse_and_logout(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    assert client.get("/health").status_code == 200
    denied = client.post(
        "/api/v1/auth/login", json={"email": admin.email, "password": "wrong"}
    )
    assert denied.status_code == 401
    assert set(denied.json()) == {"error_code", "message", "request_id"}
    original = login(client, admin, password)
    renewed = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": original["refresh_token"]}
    )
    assert renewed.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": original["refresh_token"]}
        ).status_code
        == 401
    )
    assert client.get("/api/v1/auth/me", headers=headers(original)).status_code == 401
    assert (
        client.post("/api/v1/auth/logout", headers=headers(renewed.json())).status_code
        == 204
    )
    assert (
        client.get("/api/v1/auth/me", headers=headers(renewed.json())).status_code
        == 401
    )


def test_vehicle_authorization_and_device_isolation(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    auth = headers(login(client, viewer, password))
    rows = client.get("/api/v1/vehicles", headers=auth).json()
    assert [row["id"] for row in rows] == [str(vehicle.id)]
    assert (
        client.post(
            "/api/v1/vehicles", headers=auth, json={"code": "NEW", "name": "New"}
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/vehicles/{other.id}/ai-detections", headers=auth
        ).status_code
        == 403
    )
    assert upload(client, other).status_code == 403
    device.active = False
    db.commit()
    assert upload(client, vehicle).status_code == 401


def test_receive_idempotency_pagination_and_private_image(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    message = str(uuid4())
    first = upload(client, vehicle, message)
    assert first.status_code == 200
    item = first.json()
    assert item["disease_name"] == "Bệnh đốm lá"
    assert upload(client, vehicle, message).json()["id"] == item["id"]
    assert len(db.scalars(select(Detection)).all()) == 1
    assert upload(client, vehicle, message, disease="Khác").status_code == 409
    assert client.get(item["image_url"]).status_code == 401
    auth = headers(login(client, viewer, password))
    assert client.get(item["image_url"], headers=auth).content == image_bytes()
    assert upload(client, vehicle).status_code == 200
    listing = client.get(
        f"/api/v1/vehicles/{vehicle.id}/ai-detections?limit=1", headers=auth
    ).json()
    assert len(listing["items"]) == 1
    assert listing["next_cursor"]
    second = client.get(
        f"/api/v1/vehicles/{vehicle.id}/ai-detections",
        params={"limit": 1, "cursor": listing["next_cursor"]},
        headers=auth,
    ).json()
    assert second["items"][0]["id"] != listing["items"][0]["id"]
    assert second["next_cursor"] is None
    assert (
        client.get(
            f"/api/v1/vehicles/{vehicle.id}/ai-detections",
            params={"cursor": "not-a-cursor"},
            headers=auth,
        ).status_code
        == 422
    )


def test_invalid_upload_and_optional_confidence(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    assert upload(client, vehicle, image=b"not an image").status_code == 415
    assert upload(client, vehicle, confidence=95).status_code == 422
    assert upload(client, vehicle, confidence=None).status_code == 200
    assert (
        upload(client, vehicle, image=b"x" * (settings.max_image_bytes + 1)).status_code
        == 413
    )
    response = client.post(
        f"/api/v1/vehicles/{vehicle.id}/ai-detections",
        headers={"Authorization": "Bearer test-device-key"},
        data={
            "metadata": json.dumps(
                {
                    "message_id": str(uuid4()),
                    "disease_name": "Test",
                    "captured_at": "2026-11-23T08:00:00",
                }
            )
        },
        files={"image": ("leaf.jpg", image_bytes(), "image/jpeg")},
    )
    assert response.status_code == 422


def test_expired_session(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    from app.models import RefreshSession

    tokens = login(client, admin, password)
    session = db.scalar(
        select(RefreshSession).where(
            RefreshSession.token_hash == digest(tokens["refresh_token"])
        )
    )
    session.expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert client.get("/api/v1/auth/me", headers=headers(tokens)).status_code == 401
