"""Prayer times, qibla and Ramadan calendar endpoints."""

from __future__ import annotations

import math
from datetime import date as date_cls
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query

from ..schemas import PrayerTimesOut, QiblaOut, RamadanDay, RamadanOut
from ..services import hijri
from ..services.prayer import (
    CALC_METHODS,
    PRAYER_KEYS,
    compute_prayer_times,
    format_hour,
    haversine_km,
    julian_date,
    local_tz_offset_now,
    next_prayer,
    qibla_bearing,
)
from ..utils import parse_date

router = APIRouter(prefix="/api", tags=["prayer"])


def _validate_coordinates(latitude: float, longitude: float) -> None:
    if not -90 <= latitude <= 90:
        raise HTTPException(status_code=422, detail="latitude -90..90 oralig'ida bo'lishi kerak")
    if not -180 <= longitude <= 180:
        raise HTTPException(status_code=422, detail="longitude -180..180 oralig'ida bo'lishi kerak")


@router.get("/prayer-times", response_model=PrayerTimesOut)
def prayer_times(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    date: str | None = Query(default=None, description="YYYY-MM-DD"),
    tz: float | None = Query(default=None, ge=-14, le=14),
    method: str = Query(default="MWL"),
    asr: int = Query(default=2, ge=1, le=2),
) -> PrayerTimesOut:
    try:
        day = parse_date(date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="date YYYY-MM-DD formatida bo'lishi kerak") from exc

    method_key = method.upper()
    if method_key not in CALC_METHODS:
        raise HTTPException(
            status_code=422,
            detail=f"Noma'lum method. Mavjudlari: {', '.join(CALC_METHODS)}",
        )

    tz_offset = local_tz_offset_now() if tz is None else tz
    result = compute_prayer_times(
        day, latitude, longitude, tz_offset, asr_factor=asr, method_key=method_key
    )

    times = {key: result[key] for key in PRAYER_KEYS}
    formatted = {key: format_hour(value) for key, value in times.items()}

    now_utc = datetime.now(timezone.utc)
    now_local = (now_utc.hour + now_utc.minute / 60 + tz_offset) % 24
    upcoming = next_prayer(times, now_local) if date is None or day == date_cls.today() else None

    return PrayerTimesOut(
        date=day.isoformat(),
        latitude=latitude,
        longitude=longitude,
        timezone=tz_offset,
        method=method_key,
        asr=asr,
        times=times,
        formatted=formatted,
        high_latitude=bool(result["high_latitude_used"]),
        next_prayer=upcoming,
    )


@router.get("/qibla", response_model=QiblaOut)
def qibla(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
) -> QiblaOut:
    _validate_coordinates(latitude, longitude)
    bearing = qibla_bearing(latitude, longitude)
    distance = haversine_km(latitude, longitude, 21.4225, 39.8262)
    return QiblaOut(
        latitude=latitude,
        longitude=longitude,
        bearing=round(bearing, 2),
        distance_km=round(distance, 1),
        kaaba={"latitude": 21.4225, "longitude": 39.8262},
    )


@router.get("/ramadan", response_model=RamadanOut)
def ramadan_calendar(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    tz: float | None = Query(default=None, ge=-14, le=14),
    method: str = Query(default="MWL"),
    asr: int = Query(default=2, ge=1, le=2),
    hijri_year: int | None = Query(default=None, ge=1400, le=1600),
) -> RamadanOut:
    _validate_coordinates(latitude, longitude)
    method_key = method.upper()
    if method_key not in CALC_METHODS:
        raise HTTPException(status_code=422, detail="Noma'lum method")

    tz_offset = local_tz_offset_now() if tz is None else tz
    today = date_cls.today()
    current = hijri.jd_to_islamic(julian_date(today))

    year = hijri_year
    if year is None:
        year = current.year if current.month <= 9 else current.year + 1

    days: list[RamadanDay] = []
    for day_number in range(1, 31):
        jd = hijri.islamic_to_jd(year, 9, day_number)
        # 30-kun ba'zi yillarda mavjud bo'lmasligi mumkin — keyingi oyga o'tib ketmasin.
        if hijri.jd_to_islamic(jd).month != 9:
            break
        gregorian = hijri.jdn_to_gregorian(math.floor(jd + 0.5))
        times = compute_prayer_times(
            gregorian, latitude, longitude, tz_offset, asr_factor=asr, method_key=method_key
        )
        days.append(
            RamadanDay(
                day=day_number,
                gregorian_date=gregorian.isoformat(),
                hijri_year=year,
                sahar=format_hour(times["fajr"]),
                iftar=format_hour(times["maghrib"]),
            )
        )

    if not days:
        raise HTTPException(status_code=500, detail="Ramazon taqvimini hisoblab bo'lmadi")
    return RamadanOut(hijri_year=year, days=days)
