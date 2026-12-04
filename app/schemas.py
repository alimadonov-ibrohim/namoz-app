"""Pydantic request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=200)
    name: str = Field(default="", max_length=120)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("A valid email address is required")
        return value


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    is_admin: bool
    is_active: bool
    created_at: datetime


class UpdateMeIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, min_length=6, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------------------------------------------------------------- tracker
class TrackerIn(BaseModel):
    fajr: bool | None = None
    dhuhr: bool | None = None
    asr: bool | None = None
    maghrib: bool | None = None
    isha: bool | None = None
    note: str | None = Field(default=None, max_length=2000)


class TrackerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: str
    fajr: bool
    dhuhr: bool
    asr: bool
    maghrib: bool
    isha: bool
    note: str | None = None
    updated_at: datetime | None = None


class TrackerStatsOut(BaseModel):
    days: int
    total_prayers: int
    completed_prayers: int
    completion_rate: float
    current_streak: int
    best_streak: int


class TasbehIn(BaseModel):
    count: int = Field(default=0, ge=0, le=1_000_000)
    target: int = Field(default=33, ge=1, le=100_000)


class TasbehOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: str
    count: int
    target: int
    updated_at: datetime | None = None


# ---------------------------------------------------------------- prayer
class PrayerTimesOut(BaseModel):
    date: str
    latitude: float
    longitude: float
    timezone: float
    method: str
    asr: int
    times: dict[str, float | None]
    formatted: dict[str, str]
    high_latitude: bool
    next_prayer: str | None = None


class QiblaOut(BaseModel):
    latitude: float
    longitude: float
    bearing: float
    distance_km: float
    kaaba: dict[str, float]


class RamadanDay(BaseModel):
    day: int
    gregorian_date: str
    hijri_year: int
    sahar: str
    iftar: str


class RamadanOut(BaseModel):
    hijri_year: int
    days: list[RamadanDay]


# ---------------------------------------------------------------- content
class ContentItemIn(BaseModel):
    kind: str = Field(min_length=1, max_length=60)
    slug: str | None = Field(default=None, max_length=160)
    sort_order: int = 0
    data: Any


class ContentItemUpdate(BaseModel):
    kind: str | None = Field(default=None, min_length=1, max_length=60)
    slug: str | None = Field(default=None, max_length=160)
    sort_order: int | None = None
    data: Any | None = None


class ContentItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    slug: str
    sort_order: int
    data: Any
    updated_at: datetime | None = None


# ---------------------------------------------------------------- misc
class SettingIn(BaseModel):
    value: str


class SettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    value: str
    updated_at: datetime | None = None


class GoldPriceOut(BaseModel):
    price_per_gram_uzs: float
    source: str
    updated_at: str | None = None
    usd_per_ounce: float | None = None
    usd_uzs_rate: float | None = None
    note: str | None = None


class MosqueOut(BaseModel):
    id: str
    name: str
    latitude: float
    longitude: float
    distance_km: float
    tags: dict[str, Any] = {}


class MosqueSearchOut(BaseModel):
    latitude: float
    longitude: float
    radius_km: float
    count: int
    mosques: list[MosqueOut]
    source: str
    google_maps_url: str


class AdminUserOut(UserOut):
    tracker_days: int = 0


class AdminStatsOut(BaseModel):
    users: int
    admins: int
    tracker_entries: int
    content_items: int
    content_by_kind: dict[str, int]


class GoldPriceIn(BaseModel):
    price_per_gram_uzs: float = Field(gt=0, le=1_000_000_000)


class AdminUserUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    is_admin: bool | None = None
    is_active: bool | None = None


class MessageOut(BaseModel):
    detail: str
