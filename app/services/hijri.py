"""Tabular Hijri calendar helpers (ported from the frontend)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date as date_cls

ISLAMIC_EPOCH = 1948439.5


@dataclass(frozen=True)
class HijriDate:
    year: int
    month: int
    day: int


def islamic_to_jd(year: int, month: int, day: int) -> float:
    return (
        day
        + math.ceil(29.5 * (month - 1))
        + (year - 1) * 354
        + math.floor((3 + 11 * year) / 30)
        + ISLAMIC_EPOCH
        - 1
    )


def jd_to_islamic(jd: float) -> HijriDate:
    jd = math.floor(jd) + 0.5
    year = math.floor((30 * (jd - ISLAMIC_EPOCH) + 10646) / 10631)
    prior = islamic_to_jd(year, 1, 1)
    month = min(12, math.ceil((jd - (29 + prior)) / 29.5) + 1)
    day = jd - islamic_to_jd(year, month, 1) + 1
    return HijriDate(year=year, month=month, day=int(round(day)))


def jdn_to_gregorian(jdn: int) -> date_cls:
    a = jdn + 32044
    b = math.floor((4 * a + 3) / 146097)
    c = a - math.floor((146097 * b) / 4)
    d = math.floor((4 * c + 3) / 1461)
    e = c - math.floor((1461 * d) / 4)
    m = math.floor((5 * e + 2) / 153)
    day = e - math.floor((153 * m + 2) / 5) + 1
    month = m + 3 - 12 * math.floor(m / 10)
    year = 100 * b + d - 4800 + math.floor(m / 10)
    return date_cls(year, month, day)
