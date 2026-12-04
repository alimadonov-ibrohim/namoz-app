"""Prayer time and qibla calculations.

Ported from the original client-side implementation so the API returns the
same numbers the frontend used to compute locally.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date as date_cls
from datetime import datetime, timezone

KAABA_LAT = 21.4225
KAABA_LNG = 39.8262
EARTH_RADIUS_KM = 6371.0088

CALC_METHODS: dict[str, dict] = {
    "MWL": {"fajr_angle": 18.0, "isha_angle": 17.0, "isha_minutes": None},
    "DIYANET": {"fajr_angle": 18.0, "isha_angle": 17.0, "isha_minutes": None},
    "ISNA": {"fajr_angle": 15.0, "isha_angle": 15.0, "isha_minutes": None},
    "KARACHI": {"fajr_angle": 18.0, "isha_angle": 18.0, "isha_minutes": None},
    "EGYPT": {"fajr_angle": 19.5, "isha_angle": 17.5, "isha_minutes": None},
    "MAKKAH": {"fajr_angle": 18.5, "isha_angle": None, "isha_minutes": 90.0},
}

PRAYER_KEYS = ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha")


def _rad(value: float) -> float:
    return value * math.pi / 180.0


def _deg(value: float) -> float:
    return value * 180.0 / math.pi


def _sin(value: float) -> float:
    return math.sin(_rad(value))


def _cos(value: float) -> float:
    return math.cos(_rad(value))


def _tan(value: float) -> float:
    return math.tan(_rad(value))


def _asin(value: float) -> float:
    return _deg(math.asin(value))


def _acos(value: float) -> float:
    return _deg(math.acos(value))


def _atan2(y: float, x: float) -> float:
    return _deg(math.atan2(y, x))


def _acot(value: float) -> float:
    return _deg(math.atan(1.0 / value))


def fix_angle(angle: float) -> float:
    angle = angle - 360.0 * math.floor(angle / 360.0)
    return angle + 360.0 if angle < 0 else angle


def fix_hour(hour: float) -> float:
    hour = hour - 24.0 * math.floor(hour / 24.0)
    return hour + 24.0 if hour < 0 else hour


def julian_date(day: date_cls) -> float:
    y, m, d = day.year, day.month, day.day
    if m <= 2:
        y -= 1
        m += 12
    a = math.floor(y / 100)
    b = 2 - a + math.floor(a / 4)
    return math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1)) + d + b - 1524.5


@dataclass(frozen=True)
class SunPosition:
    declination: float
    eqt: float


def sun_position(jd: float) -> SunPosition:
    d = jd - 2451545.0
    g = fix_angle(357.529 + 0.98560028 * d)
    q = fix_angle(280.459 + 0.98564736 * d)
    l = fix_angle(q + 1.915 * _sin(g) + 0.020 * _sin(2 * g))
    e = 23.439 - 0.00000036 * d
    ra = _atan2(_cos(e) * _sin(l), _cos(l)) / 15.0
    eqt = q / 15.0 - fix_hour(ra)
    declination = _asin(_sin(e) * _sin(l))
    return SunPosition(declination=declination, eqt=eqt)


def time_angle(altitude: float, latitude: float, declination: float) -> float | None:
    denominator = _cos(latitude) * _cos(declination)
    if denominator == 0:
        return None
    value = (-_sin(altitude) - _sin(latitude) * _sin(declination)) / denominator
    if value > 1 or value < -1:
        return None
    return _acos(value) / 15.0


def asr_angle(factor: int, latitude: float, declination: float) -> float | None:
    altitude = -_acot(factor + _tan(abs(latitude - declination)))
    return time_angle(altitude, latitude, declination)


def compute_prayer_times(
    day: date_cls,
    latitude: float,
    longitude: float,
    tz_offset_hours: float,
    asr_factor: int = 2,
    method_key: str = "MWL",
) -> dict:
    method = CALC_METHODS.get(method_key, CALC_METHODS["MWL"])
    jd = julian_date(day)
    sun = sun_position(jd)

    dhuhr = fix_hour(12 + tz_offset_hours - longitude / 15.0 - sun.eqt / 60.0)
    sunset_t = time_angle(0.833, latitude, sun.declination)
    sunrise = dhuhr - sunset_t if sunset_t is not None else None
    maghrib = dhuhr + sunset_t if sunset_t is not None else None
    night_length = 24 - 2 * sunset_t if sunset_t is not None else None

    fajr_t = time_angle(method["fajr_angle"], latitude, sun.declination)
    isha_t = (
        time_angle(method["isha_angle"], latitude, sun.declination)
        if method["isha_minutes"] is None
        else None
    )
    asr_t = asr_angle(asr_factor, latitude, sun.declination)
    asr = dhuhr + asr_t if asr_t is not None else None

    high_latitude_used = False

    if fajr_t is not None:
        fajr = dhuhr - fajr_t
    elif night_length is not None and sunrise is not None:
        high_latitude_used = True
        fajr = sunrise - (method["fajr_angle"] / 60.0) * night_length
    else:
        fajr = None

    if method["isha_minutes"] is not None and maghrib is not None:
        isha = maghrib + method["isha_minutes"] / 60.0
    elif isha_t is not None:
        isha = dhuhr + isha_t
    elif night_length is not None and maghrib is not None:
        high_latitude_used = True
        isha = maghrib + (method["isha_angle"] / 60.0) * night_length
    else:
        isha = None

    return {
        "fajr": fajr,
        "sunrise": sunrise,
        "dhuhr": dhuhr,
        "asr": asr,
        "maghrib": maghrib,
        "isha": isha,
        "high_latitude_used": high_latitude_used,
    }


def format_hour(hour: float | None) -> str:
    if hour is None or math.isnan(hour):
        return "—"
    hour = fix_hour(hour)
    hh = math.floor(hour)
    mm = round((hour - hh) * 60)
    if mm == 60:
        mm = 0
        hh += 1
    hh = hh % 24
    return f"{hh:02d}:{mm:02d}"


def next_prayer(times: dict, now_hour: float) -> str | None:
    order = ("fajr", "dhuhr", "asr", "maghrib", "isha")
    for key in order:
        value = times.get(key)
        if value is None:
            continue
        if fix_hour(value) >= now_hour:
            return key
    return "fajr"  # tomorrow's fajr


def qibla_bearing(latitude: float, longitude: float) -> float:
    phi_k = _rad(KAABA_LAT)
    lambda_k = _rad(KAABA_LNG)
    phi = _rad(latitude)
    lam = _rad(longitude)
    psi = math.atan2(
        math.sin(lambda_k - lam),
        math.cos(phi) * math.tan(phi_k) - math.sin(phi) * math.cos(lambda_k - lam),
    )
    return (math.degrees(psi) + 360.0) % 360.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat = _rad(lat2 - lat1)
    dlon = _rad(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(_rad(lat1)) * math.cos(_rad(lat2)) * math.sin(dlon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def local_tz_offset_now() -> float:
    """Server's current UTC offset in hours (fallback when client omits tz)."""
    offset = datetime.now(timezone.utc).astimezone().utcoffset()
    return offset.total_seconds() / 3600.0 if offset else 0.0
