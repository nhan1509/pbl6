import hashlib
import secrets
from datetime import timedelta
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import Device, RefreshSession, User, Vehicle, VehicleUser, now

passwords = PasswordHash.recommended()
dummy_hash = passwords.hash(secrets.token_urlsafe(24))
bearer = HTTPBearer(auto_error=False)


def fail(status, code, message):
    raise HTTPException(status, detail={"error_code": code, "message": message})


def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def current_user(
    auth: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    try:
        if auth is None:
            raise ValueError()
        payload = jwt.decode(
            auth.credentials,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "sid", "iat"]},
            issuer="pbl6-api",
            audience="pbl6-app",
        )
        user = db.get(User, UUID(payload["sub"]))
        session = db.get(RefreshSession, UUID(payload["sid"]))
        if (
            not user
            or not user.active
            or not session
            or session.revoked
            or session.user_id != user.id
            or session.expires_at <= now()
        ):
            raise ValueError()
        return user
    except (jwt.InvalidTokenError, ValueError, KeyError):
        fail(401, "UNAUTHORIZED", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.")


def admin(user: User = Depends(current_user)):
    if user.role != "ADMIN":
        fail(403, "FORBIDDEN", "Cần quyền quản trị.")
    return user


def authorize_vehicle(db, user, vehicle_id, write=False):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        fail(404, "NOT_FOUND", "Không tìm thấy xe.")
    if user.role == "ADMIN":
        return vehicle
    grant = db.get(VehicleUser, (vehicle_id, user.id))
    if not grant or (write and grant.permission not in ("OWNER", "OPERATOR")):
        fail(403, "FORBIDDEN", "Bạn không có quyền truy cập xe.")
    return vehicle


def current_device(
    auth: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    if auth is None:
        fail(401, "DEVICE_UNAUTHORIZED", "Thiếu thông tin xác thực Raspberry Pi.")
    device = db.scalar(
        select(Device).where(
            Device.key_hash == digest(auth.credentials), Device.active.is_(True)
        )
    )
    if not device:
        fail(401, "DEVICE_UNAUTHORIZED", "Khóa thiết bị không hợp lệ.")
    return device


def issue_tokens(db, user):
    raw = secrets.token_urlsafe(48)
    session = RefreshSession(
        user_id=user.id,
        token_hash=digest(raw),
        expires_at=now() + timedelta(days=settings.refresh_days),
    )
    db.add(session)
    db.flush()
    access = jwt.encode(
        {
            "sub": str(user.id),
            "sid": str(session.id),
            "iat": now(),
            "exp": now() + timedelta(minutes=settings.access_minutes),
            "iss": "pbl6-api",
            "aud": "pbl6-app",
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    return {
        "access_token": access,
        "refresh_token": raw,
        "token_type": "bearer",
        "expires_in": settings.access_minutes * 60,
    }
