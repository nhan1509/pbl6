import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    JSON,
    LargeBinary,
)
from sqlalchemy.orm import Mapped, mapped_column, synonym, relationship

from .db import Base


def now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column("username", String(255), unique=True)
    username = synonym("email")
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20), default="VIEWER")
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (CheckConstraint("role IN ('ADMIN','OWNER','OPERATOR','VIEWER')"),)


class Vehicle(Base):
    __tablename__ = "vehicles"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    status: Mapped[str] = mapped_column(String(30), default='UNKNOWN')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class VehicleUser(Base):
    __tablename__ = "vehicle_users"
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicles.id"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    permission: Mapped[str] = mapped_column(String(20))
    __table_args__ = (CheckConstraint("permission IN ('OWNER','OPERATOR','VIEWER')"),)


class RefreshSession(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    key_hash: Mapped[str] = mapped_column(String(64))
    active: Mapped[bool] = mapped_column(default=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Detection(Base):
    # One row per image; legacy API uses this class as its image summary.
    __tablename__ = "media_files"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id"))
    message_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    disease_name: Mapped[str] = mapped_column(String(150))
    confidence: Mapped[float | None]
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    image_name: Mapped[str] = mapped_column("storage_key", String(100))
    mission_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("missions.id"), index=True)
    station_code: Mapped[str | None] = mapped_column(String(100))
    side: Mapped[str | None] = mapped_column(String(30))
    metadata_json: Mapped[dict | None] = mapped_column(JSON)
    inference: Mapped["InferenceRun | None"] = relationship(back_populates="media", uselist=False)
    image_type: Mapped[str] = mapped_column(String(30))
    payload_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (
        UniqueConstraint("device_id", "message_id", name="uq_device_message"),
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)"),
        Index("ix_detections_vehicle_received", "vehicle_id", "received_at", "id"),
    )


class RobotJob(Base):
    __tablename__ = "commands"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    mission_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("missions.id"), index=True)
    command_type: Mapped[str | None] = mapped_column(String(50))
    payload: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column("status", String(20), default="CHO")
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    result: Mapped[dict | None] = mapped_column(JSON)


class RobotStatus(Base):
    __tablename__ = "robot_status"
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    updated: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    viewer_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    frame: Mapped[bytes | None] = mapped_column(LargeBinary)
    frame_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Mission(Base):
    __tablename__ = "missions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), index=True)
    started_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(30), default="CHO")
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stations: Mapped[list] = mapped_column(JSON, default=list)


class Camera(Base):
    __tablename__ = "cameras"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    source_type: Mapped[str] = mapped_column(String(30))
    __table_args__ = (UniqueConstraint("vehicle_id", "source_type"),)


class AIModel(Base):
    __tablename__ = "ai_models"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150))
    version: Mapped[str] = mapped_column(String(100))
    __table_args__ = (UniqueConstraint("name", "version"),)


class InferenceRun(Base):
    __tablename__ = "ai_inference_runs"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    camera_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cameras.id"))
    model_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ai_models.id"))
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media_files.id"), unique=True)
    inference_ms: Mapped[float | None]
    media: Mapped[Detection] = relationship(back_populates="inference")
    objects: Mapped[list["AIObject"]] = relationship(order_by="AIObject.id")
    model: Mapped["AIModel | None"] = relationship()


class AIObject(Base):
    __tablename__ = "ai_detections"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    inference_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ai_inference_runs.id"), index=True)
    class_name: Mapped[str] = mapped_column(String(150))
    confidence: Mapped[float | None]
    bounding_box: Mapped[list | None] = mapped_column(JSON)
    __table_args__ = (CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)"),)


class CommandResult(Base):
    __tablename__ = "command_results"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    command_id: Mapped[str] = mapped_column(ForeignKey("commands.id"), unique=True)
    success: Mapped[bool]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    payload: Mapped[dict] = mapped_column(JSON)
