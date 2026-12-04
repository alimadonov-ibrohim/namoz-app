"""Best-effort live gold price (UZS per gram) with a manual override fallback."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Setting

logger = logging.getLogger(__name__)

GOLD_URL = "https://api.gold-api.com/price/XAU"
FX_URL = "https://open.er-api.com/v6/latest/USD"
TROY_OUNCE_GRAMS = 31.1034768

SETTING_PRICE = "gold_price_per_gram_uzs"
SETTING_UPDATED = "gold_price_updated_at"
SETTING_SOURCE = "gold_price_source"


def _get(db: Session, key: str) -> str | None:
    row = db.get(Setting, key)
    return row.value if row else None


def _set(db: Session, key: str, value: str) -> None:
    row = db.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=value)
        db.add(row)
    else:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)


async def _fetch_live() -> tuple[float, float, float] | None:
    try:
        async with httpx.AsyncClient(timeout=settings.gold_timeout) as client:
            gold_response = await client.get(GOLD_URL)
            gold_response.raise_for_status()
            gold_payload = gold_response.json()
            usd_per_ounce = float(gold_payload.get("price"))

            fx_response = await client.get(FX_URL)
            fx_response.raise_for_status()
            fx_payload = fx_response.json()
            usd_uzs = float(fx_payload.get("rates", {}).get("UZS"))
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        logger.info("Live gold price unavailable: %s", exc)
        return None

    if usd_per_ounce <= 0 or usd_uzs <= 0:
        return None
    price_per_gram = usd_per_ounce / TROY_OUNCE_GRAMS * usd_uzs
    return price_per_gram, usd_per_ounce, usd_uzs


async def get_gold_price(db: Session, refresh: bool = False) -> dict:
    stored_price = _get(db, SETTING_PRICE)
    stored_updated = _get(db, SETTING_UPDATED)
    stored_source = _get(db, SETTING_SOURCE) or "manual"

    fresh_enough = False
    if stored_updated:
        try:
            updated_at = datetime.fromisoformat(stored_updated)
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - updated_at).total_seconds()
            fresh_enough = age < settings.gold_cache_seconds
        except ValueError:
            fresh_enough = False

    if not refresh and fresh_enough and stored_price:
        return {
            "price_per_gram_uzs": float(stored_price),
            "source": stored_source,
            "updated_at": stored_updated,
        }

    live = await _fetch_live()
    if live is not None:
        price, usd_per_ounce, usd_uzs = live
        now = datetime.now(timezone.utc).isoformat()
        _set(db, SETTING_PRICE, f"{price:.0f}")
        _set(db, SETTING_UPDATED, now)
        _set(db, SETTING_SOURCE, "gold-api.com")
        db.commit()
        return {
            "price_per_gram_uzs": round(price, 0),
            "source": "gold-api.com",
            "updated_at": now,
            "usd_per_ounce": usd_per_ounce,
            "usd_uzs_rate": usd_uzs,
        }

    if stored_price:
        return {
            "price_per_gram_uzs": float(stored_price),
            "source": stored_source,
            "updated_at": stored_updated,
            "note": "Live narx olinmadi — oxirgi saqlangan qiymat qaytarildi.",
        }

    return {
        "price_per_gram_uzs": 0.0,
        "source": "unavailable",
        "updated_at": None,
        "note": "Jonli narx olinmadi. Admin panel orqali qo'lda kiriting.",
    }


def set_gold_price(db: Session, price_per_gram: float) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    _set(db, SETTING_PRICE, f"{price_per_gram:.0f}")
    _set(db, SETTING_UPDATED, now)
    _set(db, SETTING_SOURCE, "manual")
    db.commit()
    return {
        "price_per_gram_uzs": float(price_per_gram),
        "source": "manual",
        "updated_at": now,
    }
