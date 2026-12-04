"""Public utility endpoints: health, mosques, gold price, meta."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import ContentItem, User
from ..schemas import GoldPriceOut, MosqueSearchOut, MosqueOut
from ..services import gold
from ..services.mosque import find_mosques
from ..services.prayer import CALC_METHODS

router = APIRouter(prefix="/api", tags=["misc"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # pragma: no cover - defensive
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "app": settings.app_name,
        "database": "up" if db_ok else "down",
        "users": db.scalar(select(func.count(User.id))) or 0,
        "content_items": db.scalar(select(func.count(ContentItem.id))) or 0,
    }


@router.get("/meta")
def meta() -> dict:
    return {
        "app": settings.app_name,
        "version": "1.0.0",
        "languages": ["uz", "ru", "en"],
        "calc_methods": [
            {"key": key, "fajr_angle": value["fajr_angle"], "isha_angle": value["isha_angle"]}
            for key, value in CALC_METHODS.items()
        ],
    }


@router.get("/mosques", response_model=MosqueSearchOut)
async def mosques(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(default=3.0, ge=0.2, le=20.0),
    limit: int = Query(default=30, ge=1, le=100),
) -> MosqueSearchOut:
    results = await find_mosques(latitude, longitude, radius_km=radius_km, limit=limit)
    return MosqueSearchOut(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        count=len(results),
        mosques=[MosqueOut(**item) for item in results],
        source="OpenStreetMap Overpass API",
        google_maps_url=f"https://www.google.com/maps/search/masjid/@{latitude},{longitude},15z",
    )


@router.get("/gold-price", response_model=GoldPriceOut)
async def gold_price(
    refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> GoldPriceOut:
    data = await gold.get_gold_price(db, refresh=refresh)
    return GoldPriceOut(**data)


@router.get("/settings/{key}")
def public_setting(key: str, db: Session = Depends(get_db)) -> dict:
    from ..models import Setting

    row = db.get(Setting, key)
    if row is None:
        raise HTTPException(status_code=404, detail="Setting topilmadi")
    return {"key": row.key, "value": row.value, "updated_at": row.updated_at}
