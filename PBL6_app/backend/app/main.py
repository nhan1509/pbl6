import base64
import hashlib
import io
import json
import logging
import os
import secrets
import warnings
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError
from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import schemas
from .config import settings
from .db import get_db
from .models import Detection, Device, RefreshSession, User, Vehicle, VehicleUser, now
from .security import (
    admin,
    authorize_vehicle,
    current_device,
    current_user,
    digest,
    dummy_hash,
    fail,
    issue_tokens,
    passwords,
)

app = FastAPI(
    title="PBL6 Backend",
    version="0.1.0",
    description="API nhận kết quả AI từ Raspberry Pi và cung cấp dữ liệu cho app Android.",
)
logger = logging.getLogger(__name__)
Image.MAX_IMAGE_PIXELS = 20_000_000


def error_response(request, status, code, message):
    return JSONResponse(
        status_code=status,
        content={
            "error_code": code,
            "message": message,
            "request_id": request.state.request_id,
        },
    )


@app.middleware("http")
async def request_context(request: Request, call_next):
    request.state.request_id = str(uuid4())
    # Bound the entire multipart request before FastAPI parses/spools the upload.
    if request.method == "POST" and (request.url.path.endswith("/ai-detections") or
                                    request.url.path.startswith("/api/")):
        limit = (settings.max_image_bytes + 65536 if request.url.path.endswith("/ai-detections")
                 else 12_000_000)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                return error_response(
                    request, 413, "REQUEST_TOO_LARGE", "Dữ liệu gửi lên vượt giới hạn."
                )
            body.extend(chunk)
        request._body = bytes(body)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    detail = exc.detail if isinstance(exc.detail, dict) else {}
    return error_response(
        request,
        exc.status_code,
        detail.get("error_code", "HTTP_ERROR"),
        detail.get("message", str(exc.detail)),
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return error_response(
        request, 422, "VALIDATION_ERROR", "Dữ liệu gửi lên không đúng định dạng."
    )


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    logger.error(
        "Database failure request_id=%s type=%s",
        request.state.request_id,
        type(exc).__name__,
    )
    return error_response(
        request, 503, "DATABASE_UNAVAILABLE", "Cơ sở dữ liệu tạm thời không khả dụng."
    )


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    logger.error(
        "Request failed request_id=%s type=%s",
        request.state.request_id,
        type(exc).__name__,
    )
    return error_response(
        request, 500, "INTERNAL_ERROR", "Không thể xử lý yêu cầu lúc này."
    )


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/api/v1/auth/login", response_model=schemas.Tokens)
def login(body: schemas.Login, db: Session = Depends(get_db)):
    user = db.scalar(
        select(User).where(User.email == body.email.strip().lower()).with_for_update()
    )
    valid = passwords.verify(body.password, user.password_hash if user else dummy_hash)
    if not user or not valid or not user.active:
        fail(401, "INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng.")
    tokens = issue_tokens(db, user)
    db.commit()
    return tokens


@app.post("/api/v1/auth/refresh", response_model=schemas.Tokens)
def refresh(body: schemas.Refresh, db: Session = Depends(get_db)):
    session = db.scalar(
        select(RefreshSession).where(
            RefreshSession.token_hash == digest(body.refresh_token)
        )
    )
    if not session:
        fail(401, "INVALID_REFRESH_TOKEN", "Phiên làm mới không hợp lệ.")
    # Keep the same lock order as login/logout so concurrent rotation cannot
    # create an active session after logout has revoked the old sessions.
    user = db.scalar(select(User).where(User.id == session.user_id).with_for_update())
    session = db.scalar(
        select(RefreshSession)
        .where(RefreshSession.id == session.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if session.revoked or session.expires_at <= now():
        fail(401, "INVALID_REFRESH_TOKEN", "Phiên làm mới không hợp lệ.")
    if not user or not user.active:
        fail(401, "UNAUTHORIZED", "Tài khoản không hoạt động.")
    session.revoked = True
    tokens = issue_tokens(db, user)
    db.commit()
    return tokens


@app.post("/api/v1/auth/logout", status_code=204)
def logout(user: User = Depends(current_user), db: Session = Depends(get_db)):
    # Revoke all sessions for this user, including their access tokens.
    db.execute(select(User).where(User.id == user.id).with_for_update())
    db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user.id)
        .values(revoked=True)
    )
    db.commit()


@app.get("/api/v1/auth/me", response_model=schemas.UserOut)
def me(user: User = Depends(current_user)):
    return user


@app.get("/api/v1/vehicles", response_model=list[schemas.VehicleOut])
def vehicles(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    query = select(Vehicle)
    if user.role != "ADMIN":
        query = query.join(VehicleUser).where(VehicleUser.user_id == user.id)
    return db.scalars(query.order_by(Vehicle.code).offset(offset).limit(limit)).all()


@app.post("/api/v1/vehicles", response_model=schemas.VehicleOut, status_code=201)
def create_vehicle(
    body: schemas.VehicleCreate,
    user: User = Depends(admin),
    db: Session = Depends(get_db),
):
    vehicle = Vehicle(**body.model_dump())
    db.add(vehicle)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        fail(409, "DUPLICATE_VEHICLE", "Mã xe đã tồn tại.")
    return vehicle


@app.put("/api/v1/vehicles/{vehicle_id}/users", status_code=204)
def grant_vehicle(
    vehicle_id: UUID,
    body: schemas.Grant,
    user: User = Depends(admin),
    db: Session = Depends(get_db),
):
    authorize_vehicle(db, user, vehicle_id)
    if not db.get(User, body.user_id):
        fail(404, "NOT_FOUND", "Không tìm thấy tài khoản.")
    grant = db.get(VehicleUser, (vehicle_id, body.user_id))
    if grant:
        grant.permission = body.permission
    else:
        db.add(VehicleUser(vehicle_id=vehicle_id, **body.model_dump()))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        fail(
            409, "CONCURRENT_UPDATE", "Quyền vừa được thay đổi. Hãy tải lại và thử lại."
        )


@app.post(
    "/api/v1/vehicles/{vehicle_id}/devices",
    response_model=schemas.DeviceOut,
    status_code=201,
)
def provision_device(
    vehicle_id: UUID,
    body: schemas.DeviceCreate,
    user: User = Depends(admin),
    db: Session = Depends(get_db),
):
    authorize_vehicle(db, user, vehicle_id)
    raw = secrets.token_urlsafe(48)
    device = Device(vehicle_id=vehicle_id, name=body.name, key_hash=digest(raw))
    db.add(device)
    db.commit()
    return {"id": device.id, "vehicle_id": vehicle_id, "api_key": raw}


@app.delete("/api/v1/devices/{device_id}", status_code=204)
def revoke_device(
    device_id: UUID, user: User = Depends(admin), db: Session = Depends(get_db)
):
    device = db.get(Device, device_id)
    if not device:
        fail(404, "NOT_FOUND", "Không tìm thấy thiết bị.")
    device.active = False
    db.commit()


def detection_out(item):
    return schemas.DetectionOut.model_validate(
        {
            **{
                field: getattr(item, field)
                for field in schemas.DetectionOut.model_fields
                if field not in ("image_url", "objects", "inference_ms", "model")
            },
            "objects": [{"class_name": o.class_name, "confidence": o.confidence, "bounding_box": o.bounding_box}
                        for o in item.inference.objects] if item.inference else [],
            "inference_ms": item.inference.inference_ms if item.inference else None,
            "model": {"name":item.inference.model.name, "version":item.inference.model.version}
                     if item.inference and item.inference.model else None,
            "image_url": f"/api/v1/vehicles/{item.vehicle_id}/ai-detections/{item.id}/image",
        }
    )


def duplicate_result(db, device_id, message_id, payload_hash):
    previous = db.scalar(
        select(Detection).where(
            Detection.device_id == device_id, Detection.message_id == message_id
        )
    )
    if previous and previous.payload_hash != payload_hash:
        fail(409, "MESSAGE_CONFLICT", "message_id đã được dùng cho kết quả khác.")
    return previous


@app.post("/api/v1/vehicles/{vehicle_id}/ai-detections", response_model=schemas.DetectionOut)
def upload_detection(vehicle_id: UUID, metadata: str = Form(max_length=4096),
                     image: UploadFile = File(), device: Device = Depends(current_device),
                     db: Session = Depends(get_db)):
    return receive_detection(vehicle_id, metadata, image, device, db)


def receive_detection(vehicle_id, metadata, image, device, db, pi_metadata=None):
    if device.vehicle_id != vehicle_id:
        fail(403, "FORBIDDEN", "Thiết bị không thuộc xe này.")
    try:
        meta = schemas.DetectionMetadata.model_validate_json(metadata)
    except ValidationError:
        fail(
            422,
            "INVALID_METADATA",
            "metadata phải có message_id, disease_name và captured_at có múi giờ.",
        )
    meta.captured_at = meta.captured_at.astimezone(timezone.utc)
    data = image.file.read(settings.max_image_bytes + 1)
    if len(data) > settings.max_image_bytes:
        fail(413, "IMAGE_TOO_LARGE", "Ảnh vượt giới hạn 8 MiB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as picture:
                image_format = picture.format
                if image_format not in ("JPEG", "PNG"):
                    fail(415, "UNSUPPORTED_IMAGE", "Chỉ nhận ảnh JPEG hoặc PNG.")
                picture.verify()
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        fail(415, "INVALID_IMAGE", "Ảnh hỏng hoặc kích thước ảnh quá lớn.")
    payload_hash = hashlib.sha256(
        meta.model_dump_json().encode() + b"\0" + data
    ).hexdigest()
    previous = duplicate_result(db, device.id, meta.message_id, payload_hash)
    if previous:
        return detection_out(previous)
    detection_id = uuid4()
    suffix = ".jpg" if image_format == "JPEG" else ".png"
    filename = f"{detection_id}{suffix}"
    settings.media_root.mkdir(parents=True, exist_ok=True)
    target = settings.media_root / filename
    temporary = settings.media_root / f"{detection_id}.tmp"
    try:
        with temporary.open("xb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    record = Detection(
        id=detection_id,
        vehicle_id=vehicle_id,
        device_id=device.id,
        **meta.model_dump(),
        image_name=filename,
        payload_hash=payload_hash,
        image_type="image/jpeg" if suffix == ".jpg" else "image/png",
    )
    db.add(record)
    db.flush()
    from .mission_data import normalize_image
    normalize_image(db, record, pi_metadata)
    device.last_seen = now()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        target.unlink(missing_ok=True)
        previous = duplicate_result(db, device.id, meta.message_id, payload_hash)
        if not previous:
            raise
        return detection_out(previous)
    return detection_out(record)


@app.get(
    "/api/v1/vehicles/{vehicle_id}/ai-detections", response_model=schemas.DetectionPage
)
def detections(
    vehicle_id: UUID,
    mission_id: UUID | None = None,
    station_code: str | None = Query(None, max_length=100),
    side: str | None = Query(None, max_length=30),
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    authorize_vehicle(db, user, vehicle_id)
    query = select(Detection).where(Detection.vehicle_id == vehicle_id)
    if mission_id:
        query = query.where(Detection.mission_id == mission_id)
    if station_code:
        query = query.where(Detection.station_code == station_code)
    if side:
        query = query.where(Detection.side == side)
    if cursor:
        try:
            timestamp, identifier = json.loads(
                base64.urlsafe_b64decode(cursor.encode())
            )
            timestamp, identifier = datetime.fromisoformat(timestamp), UUID(identifier)
            if timestamp.tzinfo is None:
                raise ValueError()
        except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
            fail(422, "INVALID_CURSOR", "Cursor không hợp lệ.")
        query = query.where(
            or_(
                Detection.received_at < timestamp,
                and_(Detection.received_at == timestamp, Detection.id < identifier),
            )
        )
    rows = db.scalars(
        query.order_by(Detection.received_at.desc(), Detection.id.desc()).limit(
            limit + 1
        )
    ).all()
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = base64.urlsafe_b64encode(
            json.dumps([last.received_at.isoformat(), str(last.id)]).encode()
        ).decode()
    return {
        "items": [detection_out(item) for item in rows[:limit]],
        "next_cursor": next_cursor,
    }


def get_detection(db, user, vehicle_id, detection_id):
    authorize_vehicle(db, user, vehicle_id)
    record = db.get(Detection, detection_id)
    if not record or record.vehicle_id != vehicle_id:
        fail(404, "NOT_FOUND", "Không tìm thấy kết quả.")
    return record


@app.get(
    "/api/v1/vehicles/{vehicle_id}/ai-detections/{detection_id}",
    response_model=schemas.DetectionOut,
)
def detection_detail(
    vehicle_id: UUID,
    detection_id: UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return detection_out(get_detection(db, user, vehicle_id, detection_id))


@app.get("/api/v1/vehicles/{vehicle_id}/ai-detections/{detection_id}/image")
def detection_image(
    vehicle_id: UUID,
    detection_id: UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    record = get_detection(db, user, vehicle_id, detection_id)
    path = settings.media_root / record.image_name
    if not path.is_file():
        fail(404, "IMAGE_NOT_FOUND", "File ảnh không khả dụng.")
    return FileResponse(
        path,
        media_type=record.image_type,
        headers={"Cache-Control": "private, no-store"},
    )


from .robot_api import router as robot_router

app.include_router(robot_router)
