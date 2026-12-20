from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)
]


class Login(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class Refresh(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=256)


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    username: str
    role: str


class VehicleCreate(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{1,50}$")
    name: Name


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    name: str
    created_at: datetime


class Grant(BaseModel):
    user_id: UUID
    permission: str = Field(pattern=r"^(OWNER|OPERATOR|VIEWER)$")


class DeviceCreate(BaseModel):
    name: Name


class DeviceOut(BaseModel):
    id: UUID
    vehicle_id: UUID
    api_key: str


class DetectionMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: UUID
    disease_name: Name
    confidence: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    captured_at: AwareDatetime


class DetectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    vehicle_id: UUID
    device_id: UUID
    message_id: UUID
    disease_name: str
    confidence: float | None
    captured_at: datetime
    received_at: datetime
    image_url: str
    mission_id: UUID | None = None
    station_code: str | None = None
    side: str | None = None
    objects: list[dict] = Field(default_factory=list)
    inference_ms: float | None = None
    model: dict | None = None


class DetectionPage(BaseModel):
    items: list[DetectionOut]
    next_cursor: str | None
