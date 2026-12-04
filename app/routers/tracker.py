"""Authenticated prayer tracker and tasbih endpoints."""

from __future__ import annotations

from datetime import date as date_cls
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import TasbehEntry, TrackerEntry, User
from ..schemas import TasbehIn, TasbehOut, TrackerIn, TrackerOut, TrackerStatsOut

router = APIRouter(prefix="/api", tags=["tracker"])

PRAYER_FIELDS = ("fajr", "dhuhr", "asr", "maghrib", "isha")


def _parse_day(value: str) -> date_cls:
    try:
        return date_cls.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="date YYYY-MM-DD formatida bo'lishi kerak") from exc


def _get_or_create(db: Session, user: User, day: date_cls) -> TrackerEntry:
    key = day.isoformat()
    entry = db.scalar(
        select(TrackerEntry).where(TrackerEntry.user_id == user.id, TrackerEntry.date == key)
    )
    if entry is None:
        entry = TrackerEntry(user_id=user.id, date=key)
        db.add(entry)
        db.flush()
    return entry


@router.get("/tracker", response_model=TrackerOut)
def get_tracker(
    date: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrackerEntry:
    day = _parse_day(date) if date else date_cls.today()
    entry = _get_or_create(db, user, day)
    db.commit()
    db.refresh(entry)
    return entry


@router.get("/tracker/range", response_model=list[TrackerOut])
def tracker_range(
    start: str = Query(...),
    end: str = Query(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TrackerEntry]:
    start_day = _parse_day(start)
    end_day = _parse_day(end)
    if end_day < start_day:
        raise HTTPException(status_code=422, detail="end start dan keyin bo'lishi kerak")
    if (end_day - start_day).days > 370:
        raise HTTPException(status_code=422, detail="Maksimal oraliq 370 kun")
    rows = db.scalars(
        select(TrackerEntry)
        .where(
            TrackerEntry.user_id == user.id,
            TrackerEntry.date >= start_day.isoformat(),
            TrackerEntry.date <= end_day.isoformat(),
        )
        .order_by(TrackerEntry.date)
    ).all()
    return list(rows)


def _is_complete(entry: TrackerEntry | None) -> bool:
    if entry is None:
        return False
    return all(bool(getattr(entry, field)) for field in PRAYER_FIELDS)


@router.get("/tracker/stats", response_model=TrackerStatsOut)
def tracker_stats(
    days: int = Query(default=30, ge=1, le=365),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrackerStatsOut:
    end_day = date_cls.today()
    start_day = end_day - timedelta(days=days - 1)
    rows = db.scalars(
        select(TrackerEntry)
        .where(
            TrackerEntry.user_id == user.id,
            TrackerEntry.date >= start_day.isoformat(),
            TrackerEntry.date <= end_day.isoformat(),
        )
        .order_by(TrackerEntry.date)
    ).all()
    by_date = {row.date: row for row in rows}

    total = days * len(PRAYER_FIELDS)
    completed = sum(
        1 for row in rows for field in PRAYER_FIELDS if getattr(row, field)
    )

    # Current streak: walk backwards from today. An incomplete today does not
    # break the streak yet (the day is still in progress).
    current_streak = 0
    cursor = end_day
    if not _is_complete(by_date.get(cursor.isoformat())):
        cursor -= timedelta(days=1)
    while cursor >= start_day and _is_complete(by_date.get(cursor.isoformat())):
        current_streak += 1
        cursor -= timedelta(days=1)

    best_streak = 0
    running = 0
    for offset in range(days):
        day = start_day + timedelta(days=offset)
        if _is_complete(by_date.get(day.isoformat())):
            running += 1
            best_streak = max(best_streak, running)
        else:
            running = 0

    rate = round(completed / total * 100, 1) if total else 0.0
    return TrackerStatsOut(
        days=days,
        total_prayers=total,
        completed_prayers=completed,
        completion_rate=rate,
        current_streak=current_streak,
        best_streak=best_streak,
    )


@router.put("/tracker/{date}", response_model=TrackerOut)
def upsert_tracker(
    date: str,
    payload: TrackerIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrackerEntry:
    day = _parse_day(date)
    entry = _get_or_create(db, user, day)
    for field in PRAYER_FIELDS:
        value = getattr(payload, field)
        if value is not None:
            setattr(entry, field, value)
    if payload.note is not None:
        entry.note = payload.note
    db.commit()
    db.refresh(entry)
    return entry


@router.get("/tasbeh", response_model=TasbehOut)
def get_tasbeh(
    date: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TasbehEntry:
    day = _parse_day(date) if date else date_cls.today()
    entry = db.scalar(
        select(TasbehEntry).where(
            TasbehEntry.user_id == user.id, TasbehEntry.date == day.isoformat()
        )
    )
    if entry is None:
        entry = TasbehEntry(user_id=user.id, date=day.isoformat(), count=0, target=33)
        db.add(entry)
        db.commit()
        db.refresh(entry)
    return entry


@router.put("/tasbeh", response_model=TasbehOut)
def upsert_tasbeh(
    payload: TasbehIn,
    date: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TasbehEntry:
    day = _parse_day(date) if date else date_cls.today()
    entry = db.scalar(
        select(TasbehEntry).where(
            TasbehEntry.user_id == user.id, TasbehEntry.date == day.isoformat()
        )
    )
    if entry is None:
        entry = TasbehEntry(user_id=user.id, date=day.isoformat())
        db.add(entry)
    entry.count = payload.count
    entry.target = payload.target
    db.commit()
    db.refresh(entry)
    return entry
