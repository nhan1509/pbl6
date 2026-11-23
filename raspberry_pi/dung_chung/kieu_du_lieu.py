"""Hợp đồng chung. Mọi phản hồi chuyển động phải mang đúng ma (generation)."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Lenh:
    ma: str
    loai: str
    tham_so: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SuKien:
    ma: str
    loai: str
    du_lieu: Any = None
